from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import Http404
from django.shortcuts import redirect
from django.urls import include, path, re_path
from django.views.defaults import page_not_found
from dashboard_module import pwa_views

urlpatterns = [
    path("manifest.webmanifest", pwa_views.manifest, name="pwa_manifest"),
    path("sw.js", pwa_views.service_worker, name="pwa_worker"),
    path("push/config/", pwa_views.push_config, name="push_config"),
    path("push/subscription/", pwa_views.push_subscription, name="push_subscription"),
    path('assignments/', include('assignments_module.urls')),
    path('student-records/', include('student_records.urls')),
    path('my-study/', include('study_module.urls')),
    path('lessons/', lambda request: redirect('courses_module:course_list'), name='lessons'),
    path("admin/", admin.site.urls),
    path("ckeditor/", include("ckeditor_uploader.urls")),
    path("blog/", include("blog_module.urls")),
    path(
        "news/",
        include("news_module.urls"),
    ),
    path('dashboard/',include('dashboard_module.urls')),
    path('auth/',include('auth_module.urls')),
    path('questions/', include('questions_module.urls')),
    path('quizzes/', include('quiz_module.urls')),
    path('', include("landing_module.urls")),
    path('courses/', include('courses_module.urls', namespace='courses_module')),
    path('plans/', include('plans_module.urls', namespace='plans_module')),
    path('tickets/', include('ticketing_module.urls', namespace='ticketing')),
    path('counseling/', include('counseling_module.urls', namespace='counseling')),
    path('reports/', include('reports_module.urls', namespace='reports_module')),
    path('classes/', include('classroom_module.urls', namespace='classroom_module')),
]

if settings.DEBUG:
    urlpatterns += [
        re_path(r"^media/ticket_attachments/", page_not_found, {"exception": Http404()}),
    ]
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )
