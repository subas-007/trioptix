from django.conf import settings
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny
from rest_framework.routers import DefaultRouter

from core.analytics_views import (
    AnalyticsOverviewView,
    ClockView,
    DemoDataView,
    ExecutiveOverviewView,
    XRayView,
)
from core.asset_views import AssetViewSet, ObjectiveScaleView
from core.assignment_views import RequirementAssignmentViewSet
from core.calendar_views import CalendarView
from core.campaigns import CampaignViewSet
from core.compliance_views import ComplianceAssessmentViewSet, RequirementAssessmentViewSet
from core.control_views import AppliedControlViewSet
from core.evidence_requests import (
    EvidenceRequestPreviewView,
    EvidenceRequestUploadView,
    EvidenceRequestViewSet,
)
from core.evidence_views import EvidenceRevisionViewSet, EvidenceViewSet
from core.reviews import ComplianceAssessmentReviewViewSet
from core.risk_views import RiskAssessmentViewSet, RiskScenarioViewSet
from core.views import (
    CHOICE_FIELDS,
    STATIC_CHOICES,
    AuditLogView,
    BuildView,
    ChoicesView,
    FilteringLabelViewSet,
    HealthView,
    PerimeterViewSet,
)
from core.vulnerability_views import VulnerabilityViewSet
from customization.views import FormSchemaListView, FormSchemaView
from global_settings.views import FeatureFlagsView, GlobalSettingsView
from governance.views import (
    FindingsAssessmentViewSet,
    FindingViewSet,
    IncidentViewSet,
    RiskAcceptanceViewSet,
    SecurityExceptionViewSet,
)
from iam.auth_views import ChangePasswordView, CurrentUserView, FirstRunView, LoginView, LogoutView
from iam.onboarding import (
    InvitationAcceptView,
    InvitationPreviewView,
    InvitationViewSet,
    PasswordResetConfirmView,
    PasswordResetView,
)
from iam.views import (
    FolderViewSet,
    PermissionViewSet,
    PersonalAccessTokenViewSet,
    RoleAssignmentViewSet,
    RoleViewSet,
    TeamViewSet,
    UserGroupViewSet,
    UserViewSet,
)
from integrations.views import ConnectionViewSet, TargetsView
from library.views import (
    FrameworkViewSet,
    LoadedLibraryViewSet,
    ReferenceControlViewSet,
    RequirementMappingSetViewSet,
    RequirementNodeViewSet,
    RiskMatrixViewSet,
    StoredLibraryViewSet,
    ThreatViewSet,
)
from notifications.views import NotificationViewSet, WebhookViewSet
from secops.views import PatchViewSet, ThreatIndicatorViewSet
from vendors.views import (
    ThirdPartyOverviewView,
    VendorFindingViewSet,
    VendorReviewViewSet,
    VendorViewSet,
)

router = DefaultRouter()
router.include_root_view = False
router.register("folders", FolderViewSet, basename="folders")
router.register("perimeters", PerimeterViewSet, basename="perimeters")
router.register("compliance-assessments", ComplianceAssessmentViewSet, basename="compliance-assessments")
router.register("requirement-assessments", RequirementAssessmentViewSet, basename="requirement-assessments")
router.register("requirement-assignments", RequirementAssignmentViewSet, basename="requirement-assignments")
router.register("applied-controls", AppliedControlViewSet, basename="applied-controls")
router.register("evidences", EvidenceViewSet, basename="evidences")
router.register("assets", AssetViewSet, basename="assets")
router.register("vulnerabilities", VulnerabilityViewSet, basename="vulnerabilities")
router.register("patches", PatchViewSet, basename="patches")
router.register("threat-intel", ThreatIndicatorViewSet, basename="threat-intel")
router.register("integrations/connections", ConnectionViewSet, basename="connections")
router.register("vendors", VendorViewSet, basename="vendors")
router.register("vendor-reviews", VendorReviewViewSet, basename="vendor-reviews")
router.register("vendor-findings", VendorFindingViewSet, basename="vendor-findings")
router.register("risk-assessments", RiskAssessmentViewSet, basename="risk-assessments")
router.register("risk-scenarios", RiskScenarioViewSet, basename="risk-scenarios")
router.register("risk-acceptances", RiskAcceptanceViewSet, basename="risk-acceptances")
router.register("security-exceptions", SecurityExceptionViewSet, basename="security-exceptions")
router.register("incidents", IncidentViewSet, basename="incidents")
router.register("findings-assessments", FindingsAssessmentViewSet, basename="findings-assessments")
router.register("findings", FindingViewSet, basename="findings")
router.register("campaigns", CampaignViewSet, basename="campaigns")
router.register(
    "compliance-assessment-reviews",
    ComplianceAssessmentReviewViewSet,
    basename="compliance-assessment-reviews",
)
router.register("evidence-revisions", EvidenceRevisionViewSet, basename="evidence-revisions")
router.register("evidence-requests", EvidenceRequestViewSet, basename="evidence-requests")
router.register("users", UserViewSet, basename="users")
router.register("user-groups", UserGroupViewSet, basename="user-groups")
router.register("teams", TeamViewSet, basename="teams")
router.register("iam/invitations", InvitationViewSet, basename="invitations")
router.register("roles", RoleViewSet, basename="roles")
router.register("role-assignments", RoleAssignmentViewSet, basename="role-assignments")
router.register("permissions", PermissionViewSet, basename="permissions")
router.register("filtering-labels", FilteringLabelViewSet, basename="filtering-labels")
router.register("iam/auth-tokens", PersonalAccessTokenViewSet, basename="auth-tokens")
router.register("notifications", NotificationViewSet, basename="notifications")
router.register("webhooks", WebhookViewSet, basename="webhooks")
router.register("stored-libraries", StoredLibraryViewSet, basename="stored-libraries")
router.register("loaded-libraries", LoadedLibraryViewSet, basename="loaded-libraries")
router.register("frameworks", FrameworkViewSet, basename="frameworks")
router.register("requirement-nodes", RequirementNodeViewSet, basename="requirement-nodes")
router.register("reference-controls", ReferenceControlViewSet, basename="reference-controls")
router.register("threats", ThreatViewSet, basename="threats")
router.register("risk-matrices", RiskMatrixViewSet, basename="risk-matrices")
router.register("requirement-mapping-sets", RequirementMappingSetViewSet, basename="requirement-mapping-sets")

choice_patterns = [
    path(f"{key}/", ChoicesView.as_view(resource_field=key), name=f"choices-{key.replace('/', '-')}")
    for key in [*CHOICE_FIELDS, *STATIC_CHOICES]
]

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("build/", BuildView.as_view(), name="build"),
    path("iam/login/", LoginView.as_view(), name="login"),
    path("iam/logout/", LogoutView.as_view(), name="logout"),
    path("iam/current-user/", CurrentUserView.as_view(), name="current-user"),
    path("iam/change-password/", ChangePasswordView.as_view(), name="change-password"),
    path("iam/first-run/", FirstRunView.as_view(), name="first-run"),
    path("iam/password-reset/", PasswordResetView.as_view(), name="password-reset"),
    path("iam/password-reset/confirm/", PasswordResetConfirmView.as_view(), name="password-reset-confirm"),
    path("iam/invitation/preview/", InvitationPreviewView.as_view(), name="invitation-preview"),
    path("iam/invitation/accept/", InvitationAcceptView.as_view(), name="invitation-accept"),
    path("evidence-request/preview/", EvidenceRequestPreviewView.as_view(), name="evidence-request-preview"),
    path("evidence-request/upload/", EvidenceRequestUploadView.as_view(), name="evidence-request-upload"),
    path("calendar/", CalendarView.as_view(), name="calendar"),
    path("xray/", XRayView.as_view(), name="xray"),
    path("settings/global/", GlobalSettingsView.as_view(), name="settings-global"),
    path("settings/feature-flags/", FeatureFlagsView.as_view(), name="settings-feature-flags"),
    path("audit-log/", AuditLogView.as_view(), name="audit-log"),
    path("analytics/overview/", AnalyticsOverviewView.as_view(), name="analytics-overview"),
    path("analytics/executive/", ExecutiveOverviewView.as_view(), name="analytics-executive"),
    path("settings/clock/", ClockView.as_view(), name="settings-clock"),
    path("settings/demo-data/", DemoDataView.as_view(), name="settings-demo-data"),
    path("third-party/overview/", ThirdPartyOverviewView.as_view(), name="third-party-overview"),
    path("integrations/targets/", TargetsView.as_view(), name="integration-targets"),
    path("form-schemas/", FormSchemaListView.as_view(), name="form-schemas"),
    path("form-schemas/<str:module>/", FormSchemaView.as_view(), name="form-schema"),
    path("schema/", SpectacularAPIView.as_view(permission_classes=[AllowAny]), name="schema"),
    *choice_patterns,
    path(
        "assets/security_objective_values/",
        ObjectiveScaleView.as_view(),
        name="choices-assets-security-objective-values",
    ),
    path("", include(router.urls)),
]

if settings.DEBUG:
    urlpatterns.append(
        path("schema/swagger/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger")
    )
