import json
import hashlib

from urllib.parse import quote_plus
from datetime import datetime

from celery import shared_task
from langchain.chat_models import init_chat_model
from langchain.messages import HumanMessage, SystemMessage

from playwright.sync_api import sync_playwright

from .models import Snapshot, LLMResult, JobListingResult
from .llm_schemas import JobListings

@shared_task
def process_snapshots_and_summarize(llm_result_id):
    try:
        llm_result = LLMResult.objects.get(id=llm_result_id)
        llm_result.status = 'processing'
        llm_result.save()

        snapshots = Snapshot.objects.filter(llm_result_id=llm_result_id)

        data_string = ""

        for snapshot in snapshots:
            data_string += str(snapshot.data)
            data_string += '\n'

        chat = init_chat_model('gpt-4o-mini')

        structured_chat = chat.with_structured_output(JobListings)

        result = structured_chat.invoke([
            SystemMessage(content="You are a helpful assistant that summarizes job search results. Make sure to always include links."),
            HumanMessage(content="Summarize the following job search results: " + data_string)
        ])

        for job_listing in result.listings:
            job_listing_result = JobListingResult(
                llm_result = llm_result,
                title = job_listing.title,
                job_url = job_listing.job_url,
                job_type = job_listing.job_type,
                level = job_listing.level,
                summary = job_listing.summary,
                salary = job_listing.salary,
                posted = job_listing.posted,
                applicants = job_listing.applicants,
            )
            job_listing_result.save()

        llm_result.status = 'ready'
        llm_result.save()

        return f"Successfully processed and summarized LLM result for id {llm_result.id}"

    except Exception as e:
        print(str(e))
        raise

@shared_task
def scrap_jobindex(
    llm_result_id: int,
    keyword: str
) -> str:
    url = f"https://www.jobindex.dk/jobsoegning?q={quote_plus(keyword)}&sort=date&subid=1&subid=6"
    # print("URL::keyword:", keyword, "URL::", url, flush=True)
    limit: int = 5 # max 5 jobs

    with sync_playwright() as p:

        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        page.goto(url, timeout=120000, wait_until="networkidle")

        # print("URL:", page.url)
        # print("HTML snippet:", page.content()[:3000])

        # Wait for job cards to appear
        page.wait_for_selector("div.jobsearch-result")
        jobs = []

        # Extract with Playwright DOM instead of BeautifulSoup
        cards = page.query_selector_all("div.jobsearch-result")

        for card in cards[:limit]:
            title = card.query_selector("h4 a")
            company = card.query_selector(".jix-toolbar-top__company a")
            area = card.query_selector(".jix_robotjob--area")
            if area:
                area = area.inner_text().strip()

            # Description is the p elements inside PaidJob-inner. Usually 2 paragraphs.
            desc = " ".join(
                [p.inner_text().strip() for p in card.query_selector_all("p")]
            )
            link = title.get_attribute("href") if title else ""
            posted = card.query_selector(".jix-toolbar__pubdate time")

            jobs.append({
                "title": title.inner_text().strip() if title else "",
                "company": company.inner_text().strip() if company else "",
                "description": f"{desc} - Location: {area}",
                "url": link,
                "posted": posted.inner_text().strip() if posted else "",
            })
        browser.close()

    snapshot_id = hashlib.sha256(datetime.now().strftime("%m/%d/%Y, %H:%M:%S").encode()).hexdigest()[:16]

    snapshot = Snapshot(
        snapshot_id = snapshot_id,
        data = json.dumps(jobs),
        ready = True,
        llm_result_id = llm_result_id
    )
    snapshot.save()

    return "successfuly scraped jobindex jobs!"
