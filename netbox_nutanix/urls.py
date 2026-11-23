"""URL configuration for NetBox Nutanix plugin."""

from django.urls import path

from . import views

urlpatterns = [
    path("", views.NutanixDashboardView.as_view(), name="dashboard"),
    path("sync/", views.NutanixSyncView.as_view(), name="sync"),
    path("refresh/<str:server>/", views.NutanixRefreshView.as_view(), name="refresh"),
    path("import/", views.VMImportView.as_view(), name="import"),
    path("compare/", views.VMComparisonView.as_view(), name="compare"),
    path("sync-differences/", views.SyncDifferencesView.as_view(), name="sync_differences"),
]
