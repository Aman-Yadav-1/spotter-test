from django.conf import settings
from django.urls import include, path, re_path
from django.views.generic import TemplateView

urlpatterns = [
    path("api/", include("trips.urls")),
]

# In production the built React app is served from the same origin; any
# non-API path falls through to its index.html (client-side routing).
if settings.FRONTEND_DIST.exists():
    urlpatterns.append(re_path(r"^(?!api/).*$", TemplateView.as_view(template_name="index.html")))
