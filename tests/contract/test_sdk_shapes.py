"""Contract test: the databricks-sdk classes cleanroomsdk builds requests from still have the
field names the design relies on (L300 \u00a70/\u00a72, verified on databricks-sdk 0.172.0).

Offline: imports and inspects dataclasses only; never touches the network.
"""
from __future__ import annotations

import dataclasses

import pytest
from databricks.sdk.service import catalog, cleanrooms, jobs, settings

EXPECTED_FIELDS = {
    (cleanrooms, "CleanRoom"): {
        "name", "owner", "comment", "enable_shared_output", "remote_detailed_info",
        "status", "access_restricted", "output_catalog", "local_collaborator_alias",
        "created_at", "updated_at",
    },
    (cleanrooms, "CleanRoomRemoteDetail"): {
        "cloud_vendor", "region", "collaborators", "egress_network_policy",
        "package_provider_collaborator_alias", "compliance_security_profile",
    },
    (cleanrooms, "CleanRoomCollaborator"): {
        "collaborator_alias", "global_metastore_id", "invite_recipient_email",
        "invite_recipient_workspace_id",
    },
    (cleanrooms, "CleanRoomAsset"): {
        "name", "asset_type", "status", "owner_collaborator_alias", "notebook", "jar_analysis",
        "table_local_details", "view_local_details", "foreign_table_local_details",
        "volume_local_details",
    },
    (cleanrooms, "CleanRoomAssetNotebook"): {
        "notebook_content", "runner_collaborator_aliases", "environment_version", "description",
        "etag", "review_state", "reviews",
    },
    (cleanrooms, "CleanRoomAssetJarAnalysis"): {
        "main_class_name", "central_jar_file_paths", "runner_collaborator_aliases",
        "environment_version", "description", "etag", "review_state",
    },
    (cleanrooms, "CleanRoomAutoApprovalRule"): {
        "rule_id", "author_scope", "author_collaborator_alias", "runner_collaborator_alias",
        "created_at",
    },
    (cleanrooms, "CleanRoomOutputCatalog"): {"catalog_name", "status"},
    (cleanrooms, "NotebookVersionReview"): {"etag", "review_state", "comment"},
    (jobs, "CleanRoomsNotebookTask"): {
        "clean_room_name", "notebook_name", "etag", "notebook_base_parameters",
    },
    (settings, "EgressNetworkPolicyInternetAccessPolicy"): {
        "restriction_mode", "allowed_internet_destinations", "allowed_storage_destinations",
        "log_only_mode",
    },
}


@pytest.mark.parametrize(
    "module,cls_name", list(EXPECTED_FIELDS), ids=[n for _, n in EXPECTED_FIELDS]
)
def test_sdk_class_has_expected_fields(module, cls_name):
    cls = getattr(module, cls_name, None)
    assert cls is not None, f"{module.__name__}.{cls_name} is missing from databricks-sdk"
    assert dataclasses.is_dataclass(cls), f"{cls_name} is no longer a dataclass"
    actual = {f.name for f in dataclasses.fields(cls)}
    missing = EXPECTED_FIELDS[(module, cls_name)] - actual
    assert not missing, f"{cls_name} lost fields {sorted(missing)}; has {sorted(actual)}"


def test_securable_type_clean_room_exists():
    assert hasattr(catalog.SecurableType, "CLEAN_ROOM")
    assert catalog.SecurableType.CLEAN_ROOM.value == "CLEAN_ROOM"
