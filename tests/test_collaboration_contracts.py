import copy
import unittest
from scripts.validate_collaboration_contracts import load_schema, validate_record, validate_collaboration_graph

def ident(kind, local, workspace="ws-a"):
    return {"workspace_id": workspace, "entity_type": kind, "local_id": local}
def ref(kind, local, entity_type=None, workspace="ws-a"):
    return {"kind": kind, "identity": ident(entity_type or kind, local, workspace)}
def actor(principal="alice", kind="human"):
    return {"principal_id": principal, "actor_type": kind}
def base(kind, local):
    return {"identity": ident(kind, local), "schema_version": "1.0", "created_at": "2026-12-04T10:00:00Z"}

class CollaborationContractTests(unittest.TestCase):
    def setUp(self):
        self.thread = {**base("conversation_thread", "t1"), "scope_type": "workspace",
                       "audience": {"scope": "workspace_members"}, "created_by": actor(), "status": "open"}
        self.comment = {**base("comment", "c1"), "thread_ref": ref("conversation_thread", "t1"),
                        "author": actor(), "classification": "question", "body": "Clarify this?",
                        "audience": {"scope": "workspace_members"}, "revision": 1}
        self.grant = {**base("authority_grant", "g1"), "subject_principal_id": "alice",
                      "capability": "constraint.activate", "scope_ref": ref("task", "task1"),
                      "granted_by": "owner", "status": "active"}
        self.constraint = {**base("constraint", "x1"), "scope_ref": ref("task", "task1"),
                           "statement": "Do not change public API", "kind": "hard",
                           "enforcement_mode": "deny", "issuer": actor(), "status": "active",
                           "authority_grant_ref": ref("authority_grant", "g1"), "activated_by": actor(),
                           "waivable": False, "effective_from": "2026-12-04T10:00:00Z", "version": 1}

    def feedback(self, work_status):
        record = {**base("feedback", "f1"), "origin_ref": ref("comment", "c1"),
                  "target_ref": ref("task", "task1"), "author": actor(),
                  "requested_change": "Fix the issue", "recipient": {"principal_id": "dev"},
                  "priority": "high", "required": True, "disposition": "open",
                  "work_status": work_status, "audience": {"scope": "task_participants"}}
        if work_status == "resolved":
            record["resolution_ref"] = ref("resolution", "r1")
        return record

    def annotation(self, locator):
        return {**base("annotation", "a1"), "comment_ref": ref("comment", "c1"),
                "target_ref": ref("artifact", "a1"), "target_version": "1.0",
                "locator": locator, "anchor_status": "anchored"}

    def released_review(self):
        artifact = {**ref("artifact", "a1"), "version": "1.0"}
        session = {**base("review_session", "s1"), "scope_ref": ref("task", "task1"),
                   "reviewer_principal_ids": ["r1", "r2"], "artifact_refs": [artifact],
                   "release_policy": "all_submitted", "status": "released",
                   "release_ref": ref("review_release", "rr")}
        submissions = [
            {**base("review_submission", f"rs{i}"), "session_ref": ref("review_session", "s1"),
             "reviewer_principal_id": reviewer, "artifact_snapshot_refs": [copy.deepcopy(artifact)],
             "finding_refs": [], "submitted_at": "2026-12-04T10:00:00Z"}
            for i, reviewer in enumerate(("r1", "r2"), 1)]
        grant = {**base("authority_grant", "rg"), "subject_principal_id": "chair",
                 "capability": "review.release", "scope_ref": ref("review_session", "s1"),
                 "granted_by": "owner", "status": "active"}
        release = {**base("review_release", "rr"), "session_ref": ref("review_session", "s1"),
                   "released_by": actor("chair"), "reason": "All first passes received",
                   "authority_grant_ref": ref("authority_grant", "rg")}
        return {"ReviewSession": [session], "ReviewSubmission": submissions,
                "AuthorityGrant": [grant], "ReviewRelease": [release]}

    def test_completed_release_graph_accepts_post_transition_state(self):
        records = self.released_review()
        for kind, items in records.items():
            for item in items:
                self.assertEqual([], validate_record(kind, item))
        self.assertEqual([], validate_collaboration_graph(records))

    def test_feedback_disposition_and_resolution_accept_exact_feedback_grants(self):
        feedback = {**self.feedback("resolved"), "disposition": "accepted",
                    "disposition_actor": actor(), "disposition_grant_ref": ref("authority_grant", "fdg")}
        resolution = {**base("resolution", "r1"), "feedback_ref": ref("feedback", "f1"),
                      "status": "accepted", "resolver": actor(), "rationale": "Verified",
                      "evidence_refs": [ref("artifact", "proof")],
                      "authority_grant_ref": ref("authority_grant", "frg")}
        grants = [
            {**base("authority_grant", local), "subject_principal_id": "alice",
             "capability": capability, "scope_ref": ref("feedback", "f1"),
             "granted_by": "owner", "status": "active"}
            for local, capability in (("fdg", "feedback.disposition"), ("frg", "feedback.resolve"))]
        self.assertEqual([], validate_collaboration_graph({
            "ConversationThread": [self.thread], "Comment": [self.comment],
            "Feedback": [feedback], "Resolution": [resolution], "AuthorityGrant": grants}))

    def test_review_release_requires_human_in_schema_and_graph(self):
        records = self.released_review()
        release = records["ReviewRelease"][0]
        release["released_by"] = {**actor("chair", "agent"),
                                  "participant_binding_ref": ref("participant_binding", "binding"),
                                  "invocation_ref": ref("invocation", "inv")}
        with self.subTest(check="schema"):
            self.assertTrue(validate_record("ReviewRelease", release))
        with self.subTest(check="graph"):
            self.assertTrue(any("human" in e for e in validate_collaboration_graph(records)))

    def test_review_submission_must_match_session_snapshot_version(self):
        records = self.released_review()
        records["ReviewSubmission"][0]["artifact_snapshot_refs"][0]["version"] = "2.0"
        self.assertTrue(any("snapshot" in e for e in validate_collaboration_graph(records)))

    def test_review_snapshot_references_require_exact_versions(self):
        for kind, field in (("ReviewSession", "artifact_refs"),
                            ("ReviewSubmission", "artifact_snapshot_refs")):
            with self.subTest(kind=kind):
                records = self.released_review()
                record = records[kind][0]
                del record[field][0]["version"]
                self.assertTrue(validate_record(kind, record))

    def test_schema_valid(self):
        self.assertEqual("BT collaboration records v1", load_schema()["title"])
    def test_comment_requires_author(self):
        invalid = copy.deepcopy(self.comment); del invalid["author"]
        self.assertTrue(validate_record("Comment", invalid))
    def test_workspace_thread_cannot_have_task_ref(self):
        invalid = copy.deepcopy(self.thread); invalid["scope_ref"] = ref("task", "task1")
        self.assertTrue(validate_record("ConversationThread", invalid))
    def test_agent_requires_binding_and_invocation(self):
        invalid = copy.deepcopy(self.comment); invalid["author"] = actor("agent-1", "agent")
        self.assertTrue(validate_record("Comment", invalid))
    def test_active_constraint_requires_grant(self):
        invalid = copy.deepcopy(self.constraint); del invalid["authority_grant_ref"]
        self.assertTrue(validate_record("Constraint", invalid))
    def test_hard_constraint_must_be_enforceable(self):
        invalid = copy.deepcopy(self.constraint); invalid["enforcement_mode"] = "advisory"
        self.assertTrue(validate_record("Constraint", invalid))
    def test_cross_workspace_reference_rejected(self):
        invalid = copy.deepcopy(self.comment); invalid["thread_ref"] = ref("conversation_thread", "t1", workspace="ws-b")
        errors = validate_collaboration_graph({"ConversationThread": [self.thread], "Comment": [invalid]})
        self.assertTrue(any("crosses workspace" in error for error in errors))
    def test_comment_cannot_broaden_restricted_thread(self):
        thread = copy.deepcopy(self.thread); thread["audience"] = {"scope": "task_participants"}
        comment = copy.deepcopy(self.comment)
        errors = validate_collaboration_graph({"ConversationThread": [thread], "Comment": [comment]})
        self.assertTrue(any("cannot broaden" in error for error in errors))
    def test_task_thread_cannot_be_workspace_visible(self):
        thread = {**base("conversation_thread", "task-thread"), "scope_type": "task",
                  "scope_ref": ref("task", "task1"), "audience": {"scope": "workspace_members"},
                  "created_by": actor(), "status": "open"}
        errors = validate_collaboration_graph({"ConversationThread": [thread]})
        self.assertTrue(any("audience is too broad" in error for error in errors))
    def test_external_reference_can_be_checked_against_domain_index(self):
        comment = copy.deepcopy(self.comment)
        comment["target_ref"] = ref("task", "task1")
        missing = validate_collaboration_graph({"ConversationThread": [self.thread], "Comment": [comment]},
                                               known_references=set())
        present = validate_collaboration_graph({"ConversationThread": [self.thread], "Comment": [comment]},
                                               known_references={("ws-a", "task", "task1")})
        self.assertTrue(any("unresolved task" in error for error in missing))
        self.assertFalse(any("unresolved task" in error for error in present))
    def test_missing_parent_rejected(self):
        invalid = copy.deepcopy(self.comment); invalid["parent_comment_ref"] = ref("comment", "missing")
        errors = validate_collaboration_graph({"ConversationThread": [self.thread], "Comment": [invalid]})
        self.assertTrue(any("unresolved comment" in error for error in errors))
    def test_grant_scope_must_match(self):
        grant = copy.deepcopy(self.grant); grant["scope_ref"] = ref("task", "other")
        errors = validate_collaboration_graph({"AuthorityGrant": [grant], "Constraint": [self.constraint]})
        self.assertTrue(any("scope" in error for error in errors))
    def test_nonwaivable_constraint_cannot_be_waived(self):
        waiver = {**base("constraint_waiver", "w1"), "constraint_ref": ref("constraint", "x1"),
                  "scope_ref": ref("task", "task1"), "reason": "exception", "issuer": actor(),
                  "authority_grant_ref": ref("authority_grant", "gw"), "expires_at": "2026-12-05T10:00:00Z"}
        grant = {**base("authority_grant", "gw"), "subject_principal_id": "alice",
                 "capability": "constraint.waive", "scope_ref": ref("task", "task1"),
                 "granted_by": "owner", "status": "active"}
        errors = validate_collaboration_graph({"Constraint": [self.constraint], "ConstraintWaiver": [waiver], "AuthorityGrant": [grant]})
        self.assertTrue(any("non-waivable" in error for error in errors))

    def test_waiver_may_be_non_expiring(self):
        constraint = copy.deepcopy(self.constraint)
        constraint["waivable"] = True
        waiver = {**base("constraint_waiver", "w1"), "constraint_ref": ref("constraint", "x1"),
                  "scope_ref": ref("task", "task1"), "reason": "Approved exception",
                  "issuer": actor(), "authority_grant_ref": ref("authority_grant", "gw")}
        waiver_grant = {**base("authority_grant", "gw"), "subject_principal_id": "alice",
                        "capability": "constraint.waive", "scope_ref": ref("task", "task1"),
                        "granted_by": "owner", "status": "active"}
        self.assertEqual([], validate_record("ConstraintWaiver", waiver))
        errors = validate_collaboration_graph(
            {"Constraint": [constraint], "ConstraintWaiver": [waiver],
             "AuthorityGrant": [self.grant, waiver_grant]}
        )
        self.assertEqual([], errors)

    def test_feedback_uses_documented_work_statuses(self):
        statuses = ["unacknowledged", "acknowledged", "in_progress", "blocked", "resolved"]
        for status in statuses:
            with self.subTest(status=status):
                self.assertEqual([], validate_record("Feedback", self.feedback(status)))
        for obsolete in ["open", "closed"]:
            with self.subTest(status=obsolete):
                self.assertTrue(validate_record("Feedback", self.feedback(obsolete)))

    def test_resolved_feedback_requires_resolution(self):
        feedback = self.feedback("resolved")
        feedback.pop("resolution_ref")
        errors = validate_record("Feedback", feedback)
        self.assertTrue(any("resolution_ref" in error for error in errors))

    def test_line_range_requires_ordered_bounds(self):
        annotation = self.annotation({"kind": "line_range", "start": 2, "end": 5})
        valid_errors = validate_collaboration_graph({"Annotation": [annotation]})
        self.assertFalse(any("line range start exceeds end" in error for error in valid_errors))
        annotation["locator"] = {"kind": "line_range", "start": 5, "end": 2}
        errors = validate_collaboration_graph({"Annotation": [annotation]})
        self.assertTrue(any("line range start exceeds end" in error for error in errors))

    def test_each_locator_kind_requires_its_locator(self):
        cases = {
            "line_range": {"start": 1, "end": 2},
            "section": {"path": "overview"},
            "json_pointer": {"path": "/properties/name"},
            "symbol": {"symbol": "validate"},
            "object": {"object_id": "node-1"},
        }
        required_fields = {
            "line_range": ("start", "end"),
            "section": ("path",),
            "json_pointer": ("path",),
            "symbol": ("symbol",),
            "object": ("object_id",),
        }
        for kind, fields in cases.items():
            with self.subTest(kind=kind):
                annotation = self.annotation({"kind": kind, **fields})
                self.assertEqual([], validate_record("Annotation", annotation))
                for field in required_fields[kind]:
                    invalid = copy.deepcopy(annotation)
                    invalid["locator"].pop(field)
                    self.assertTrue(validate_record("Annotation", invalid))

    def test_resolved_feedback_requires_accepted_resolution(self):
        feedback = {**self.feedback("resolved"),
                    "disposition": "accepted", "disposition_actor": actor(),
                    "disposition_grant_ref": ref("authority_grant", "fdg")}
        resolution = {**base("resolution", "r1"), "feedback_ref": ref("feedback", "f1"),
                      "status": "proposed", "resolver": actor(), "rationale": "Done"}
        grant = {**base("authority_grant", "fdg"), "subject_principal_id": "alice",
                 "capability": "feedback.disposition", "scope_ref": ref("feedback", "f1"),
                 "granted_by": "owner", "status": "active"}
        errors = validate_collaboration_graph({"Feedback": [feedback], "Resolution": [resolution], "AuthorityGrant": [grant]})
        self.assertTrue(any("accepted resolution" in error for error in errors))
    def test_accepted_resolution_requires_evidence_and_grant(self):
        resolution = {**base("resolution", "r1"), "feedback_ref": ref("feedback", "f1"),
                      "status": "accepted", "resolver": actor(), "rationale": "Done", "evidence_refs": []}
        self.assertTrue(validate_record("Resolution", resolution))
    def test_review_release_waits_for_all_first_passes(self):
        session = {**base("review_session", "s1"), "scope_ref": ref("task", "task1"),
                   "reviewer_principal_ids": ["r1", "r2"], "artifact_refs": [ref("artifact", "a1")],
                   "release_policy": "all_submitted", "status": "isolated"}
        submission = {**base("review_submission", "rs1"), "session_ref": ref("review_session", "s1"),
                      "reviewer_principal_id": "r1", "artifact_snapshot_refs": [ref("artifact", "a1")],
                      "finding_refs": [], "submitted_at": "2026-12-04T10:00:00Z"}
        grant = {**base("authority_grant", "rg"), "subject_principal_id": "chair",
                 "capability": "review.release", "scope_ref": ref("review_session", "s1"),
                 "granted_by": "owner", "status": "active"}
        release = {**base("review_release", "rr"), "session_ref": ref("review_session", "s1"),
                   "released_by": actor("chair"), "reason": "Ready", "authority_grant_ref": ref("authority_grant", "rg")}
        errors = validate_collaboration_graph({"ReviewSession": [session], "ReviewSubmission": [submission],
                                               "ReviewRelease": [release], "AuthorityGrant": [grant]})
        self.assertTrue(any("have not submitted" in error for error in errors))
    def test_unknown_collection_rejected(self):
        self.assertTrue(validate_collaboration_graph({"Unknown": [{}]}))

    def test_valid_until_mixed_offsets_compare_as_times(self):
        grant = copy.deepcopy(self.grant)
        grant["valid_until"] = "2026-12-04T10:30:00+05:00"
        errors = validate_collaboration_graph({"AuthorityGrant": [grant]})
        self.assertTrue(any("valid_until must be later" in error for error in errors))

    def test_valid_until_later_instant_is_accepted(self):
        grant = copy.deepcopy(self.grant)
        grant["valid_until"] = "2026-12-04T16:00:00+05:00"
        errors = validate_collaboration_graph({"AuthorityGrant": [grant]})
        self.assertFalse(any("valid_until" in error for error in errors))

    def test_effective_until_mixed_offsets_compare_as_times(self):
        constraint = copy.deepcopy(self.constraint)
        constraint["effective_until"] = "2026-12-04T10:30:00+05:00"
        grant = copy.deepcopy(self.grant)
        errors = validate_collaboration_graph({"AuthorityGrant": [grant], "Constraint": [constraint]})
        self.assertTrue(any("effective_until must be later" in error for error in errors))

    def test_naive_timestamps_report_invalid_not_crash(self):
        grant = copy.deepcopy(self.grant)
        grant["valid_until"] = "2026-12-05T10:00:00"
        errors = validate_collaboration_graph({"AuthorityGrant": [grant]})
        self.assertTrue(any("invalid authority grant timestamp" in error for error in errors))

    def test_lowercase_z_and_short_fractions_are_accepted(self):
        from scripts.validate_collaboration_contracts import _parse_timestamp
        self.assertIsNotNone(_parse_timestamp("2026-12-04T10:00:00z"))
        self.assertIsNotNone(_parse_timestamp("2026-12-04T10:00:00.5Z"))
        self.assertIsNotNone(_parse_timestamp("2026-12-04T10:00:00.52Z"))
        self.assertIsNotNone(_parse_timestamp("2026-12-04T10:00:00.1234567Z"))


if __name__ == "__main__":
    unittest.main()
