from django.urls import path
from django.contrib.auth import views as auth_views

from .views import signup, logout_user

urlpatterns = [
    path('login/', auth_views.LoginView.as_view(template_name='accounts/login.html', redirect_authenticated_user=True), name='login'),
    path('logout/', logout_user, name='logout'),
    path('signup/', signup, name='signup'),
]
