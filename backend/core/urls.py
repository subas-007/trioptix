from django.conf import settings
from django.urls import include, path, re_path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.routers import DefaultRouter

from assistant.views import AssistantChatView, AssistantSettingsView, AssistantStatusView
from core import monitoring
from core.analytics_views import (
    AnalyticsOverviewView,
    ClockView,
    DemoDataView,
    ExecutiveOverviewView,
    XRayView,
)
from core.asset_views import AssetViewSet, ObjectiveScaleView
from core.assignment_views import RequirementAssignmentViewSet
from core.audit_shares import AuditShareFileView, AuditShareOpenView, AuditShareViewSet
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
from core.reviews import ComplianceAssessmentReviewViewSet, RiskAssessmentReviewViewSet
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
from ebios.views import (
    EbiosStudyViewSet,
    FearedEventViewSet,
    OperationalScenarioViewSet,
    RoToViewSet,
    StakeholderViewSet,
    StrategicScenarioViewSet,
)
from global_settings.views import FeatureFlagsView, GlobalSettingsView
from governance.views import (
    FindingsAssessmentViewSet,
    FindingViewSet,
    IncidentViewSet,
    RiskAcceptanceViewSet,
    SecurityExceptionViewSet,
)
from iam import scim
from iam import sso_views as ssov
from iam import two_factor_views as tfv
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
from integrations.ticket_views import TicketViewSet
from integrations.views import ConnectionViewSet, TargetsView
from library.draft_views import LibraryDraftViewSet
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
from questionnaires.views import (
    QuestionnaireLinkView,
    QuestionnaireRemoveFileView,
    QuestionnaireRequestViewSet,
    QuestionnaireSaveView,
    QuestionnaireUploadView,
    QuestionnaireViewSet,
)
from reporting.views import FeedCsvView, FeedListView, FeedView, MetricViewSet
from resilience.views import AssetAssessmentViewSet, BusinessImpactAnalysisViewSet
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
router.register("risk-assessment-reviews", RiskAssessmentReviewViewSet, basename="risk-assessment-reviews")
router.register("evidence-revisions", EvidenceRevisionViewSet, basename="evidence-revisions")
router.register("evidence-requests", EvidenceRequestViewSet, basename="evidence-requests")
router.register("questionnaires", QuestionnaireViewSet, basename="questionnaires")
router.register("tickets", TicketViewSet, basename="tickets")
router.register(
    "business-impact-analyses", BusinessImpactAnalysisViewSet, basename="business-impact-analyses"
)
router.register("asset-assessments", AssetAssessmentViewSet, basename="asset-assessments")
router.register("ebios-studies", EbiosStudyViewSet, basename="ebios-studies")
router.register("metrics", MetricViewSet, basename="metrics")
router.register("feared-events", FearedEventViewSet, basename="feared-events")
router.register("ro-to", RoToViewSet, basename="ro-to")
router.register("stakeholders", StakeholderViewSet, basename="stakeholders")
router.register("strategic-scenarios", StrategicScenarioViewSet, basename="strategic-scenarios")
router.register("operational-scenarios", OperationalScenarioViewSet, basename="operational-scenarios")
router.register("questionnaire-requests", QuestionnaireRequestViewSet, basename="questionnaire-requests")
router.register("audit-shares", AuditShareViewSet, basename="audit-shares")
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
router.register("library-drafts", LibraryDraftViewSet, basename="library-drafts")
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
    path("health/ready/", monitoring.ReadyView.as_view(), name="health-ready"),
    path("health/metrics/", monitoring.metrics_view, name="health-metrics"),
    path("build/", BuildView.as_view(), name="build"),
    path("iam/login/", LoginView.as_view(), name="login"),
    path("iam/login/verify/", tfv.LoginVerifyView.as_view(), name="login-verify"),
    path(
        "iam/login/security-key/options/", tfv.LoginSecurityKeyOptionsView.as_view(), name="login-key-options"
    ),
    path("iam/login/enroll/", tfv.LoginEnrollView.as_view(), name="login-enroll"),
    path("iam/login/enroll/confirm/", tfv.LoginEnrollConfirmView.as_view(), name="login-enroll-confirm"),
    path("iam/two-factor/", tfv.TwoFactorView.as_view(), name="two-factor"),
    path("iam/two-factor/totp/", tfv.TotpView.as_view(), name="two-factor-totp"),
    path("iam/two-factor/totp/confirm/", tfv.TotpConfirmView.as_view(), name="two-factor-totp-confirm"),
    path("iam/two-factor/recovery-codes/", tfv.RecoveryCodesView.as_view(), name="two-factor-recovery"),
    path(
        "iam/two-factor/security-keys/options/",
        tfv.SecurityKeyOptionsView.as_view(),
        name="two-factor-key-options",
    ),
    path("iam/two-factor/security-keys/", tfv.SecurityKeysView.as_view(), name="two-factor-keys"),
    path(
        "iam/two-factor/security-keys/<uuid:pk>/", tfv.SecurityKeyDetailView.as_view(), name="two-factor-key"
    ),
    path("users/<uuid:pk>/reset-two-factor/", tfv.ResetTwoFactorView.as_view(), name="reset-two-factor"),
    path("iam/sso/providers/", ssov.ProvidersView.as_view(), name="sso-providers"),
    path("iam/sso/oidc/start/", ssov.OidcStartView.as_view(), name="sso-oidc-start"),
    path("iam/sso/oidc/finish/", ssov.OidcFinishView.as_view(), name="sso-oidc-finish"),
    path("iam/sso/saml/start/", ssov.SamlStartView.as_view(), name="sso-saml-start"),
    path("iam/sso/saml/acs/", ssov.SamlAcsView.as_view(), name="sso-saml-acs"),
    path("iam/sso/saml/metadata/", ssov.SamlMetadataView.as_view(), name="sso-saml-metadata"),
    path("iam/sso/exchange/", ssov.ExchangeView.as_view(), name="sso-exchange"),
    path("iam/sign-in-settings/", ssov.SignInSettingsView.as_view(), name="sign-in-settings"),
    path("iam/scim-tokens/", ssov.ScimTokensView.as_view(), name="scim-tokens"),
    path("iam/scim-tokens/<uuid:pk>/", ssov.ScimTokenView.as_view(), name="scim-token"),
    re_path(r"^scim/v2/Users/?$", scim.UsersView.as_view(), name="scim-users"),
    re_path(r"^scim/v2/Users/(?P<pk>[^/]+)/?$", scim.UserView.as_view(), name="scim-user"),
    re_path(r"^scim/v2/Groups/?$", scim.GroupsView.as_view(), name="scim-groups"),
    re_path(r"^scim/v2/Groups/(?P<pk>[^/]+)/?$", scim.GroupView.as_view(), name="scim-group"),
    re_path(
        r"^scim/v2/ServiceProviderConfig/?$", scim.ServiceProviderConfigView.as_view(), name="scim-config"
    ),
    re_path(r"^scim/v2/ResourceTypes/?$", scim.ResourceTypesView.as_view(), name="scim-types"),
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
    path("questionnaire-link/", QuestionnaireLinkView.as_view(), name="questionnaire-link"),
    path("questionnaire-link/save/", QuestionnaireSaveView.as_view(), name="questionnaire-link-save"),
    path("questionnaire-link/upload/", QuestionnaireUploadView.as_view(), name="questionnaire-link-upload"),
    path(
        "questionnaire-link/remove-file/",
        QuestionnaireRemoveFileView.as_view(),
        name="questionnaire-link-remove",
    ),
    path("audit-share/", AuditShareOpenView.as_view(), name="audit-share-open"),
    path("audit-share/file/", AuditShareFileView.as_view(), name="audit-share-file"),
    path("calendar/", CalendarView.as_view(), name="calendar"),
    path("xray/", XRayView.as_view(), name="xray"),
    path("assistant/", AssistantStatusView.as_view(), name="assistant-status"),
    path("assistant/settings/", AssistantSettingsView.as_view(), name="assistant-settings"),
    path("assistant/chat/", AssistantChatView.as_view(), name="assistant-chat"),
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
    # P5 (pen test): signed-in only, SPECTACULAR_SETTINGS["SERVE_PERMISSIONS"].
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    *choice_patterns,
    path(
        "assets/security_objective_values/",
        ObjectiveScaleView.as_view(),
        name="choices-assets-security-objective-values",
    ),
    # R3-5: read-only feeds for Power BI, with a personal access token.
    path("feeds/", FeedListView.as_view(), name="feeds"),
    path("feeds/<slug:dataset>/", FeedView.as_view(), name="feed"),
    path("feeds/<slug:dataset>/csv/", FeedCsvView.as_view(), name="feed-csv"),
    path("", include(router.urls)),
]

if settings.DEBUG:
    urlpatterns.append(
        path("schema/swagger/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger")
    )
