# RaheB Human Professional Academy — Curriculum and Assessment Blueprint

Status: curriculum design baseline; courses, assessments and credential issuance are not yet live.

## Learning promise

Every member should learn to work with AI safely in the context of a profession, build and maintain a professional representative from approved knowledge, and demonstrate human-in-the-loop oversight. This learning record complements—not replaces—formal qualifications, licences, regulated professional training or employer-specific induction.

## Learning pathways

### RH-101 — AI Foundations for Everyone
Audience: beginners, job seekers and experienced professionals.
Prerequisites: none.
Learning outcomes:
- Explain what common AI systems can and cannot reliably do.
- Distinguish generated content from verified facts and evidence.
- Identify hallucination, bias, uncertainty and automation failure.
- Apply safe prompting, source checking and privacy-aware use.
- Recognise tasks that should not be delegated to AI.
Assessment: short knowledge check plus scenario exercise in which the learner identifies unsupported claims and unsafe data handling.
Evidence: assessment version, score, rubric version, learner response and assessor/automated marking provenance.

### RH-201 — AI for Your Profession
Audience: learners who have completed RH-101 or demonstrated equivalent knowledge.
Learning outcomes:
- Map a profession into tasks, decisions, inputs, outputs and stakeholders.
- Separate assistive tasks from tasks requiring accountable human judgement.
- Identify confidentiality, safety, legal, financial and reputational risks.
- Define measurable quality, time, error and escalation criteria.
- Draft an employer-neutral professional AI task map.
Assessment: role-based task map with risk classification and a rationale for human checkpoints.
Evidence: profession taxonomy version, task map, rubric and review result.

### RH-301 — Build and Train Your Professional Representative
Audience: members building a personal representative.
Learning outcomes:
- Create a clear professional identity without fabricating credentials.
- Identify sources for knowledge claims and distinguish self-asserted from verified evidence.
- Review extracted CV/profile claims before approving them.
- Curate approved knowledge, examples and correction history.
- Test representative outputs against profession-specific acceptance criteria.
- Maintain versions and withdraw inaccurate or outdated knowledge.
Assessment: assemble a synthetic representative knowledge pack, approve/reject claims, run test cases and explain corrections.
Evidence: source manifest, approval record, representative version, test suite and results.
Safety boundary: no real CV upload or personal-data ingestion in this course until secure upload and privacy controls are production-approved.

### RH-401 — Human-in-the-Loop Professional AI Oversight
Audience: learners who will supervise AI-supported professional work.
Learning outcomes:
- Review outputs against source evidence and task requirements.
- Identify uncertainty, omissions, unsupported conclusions and conflicts.
- Select approve, request correction, escalate or reject appropriately.
- Distinguish AI preparation from human decision and execution.
- Record review rationale and disclose AI involvement.
- Stop a workflow when required authority or evidence is missing.
Assessment: timed case simulations with injected errors, conflicting evidence and ambiguous authority. The learner must make and justify review decisions.
Evidence: case version, rubric, decision trace, assessor result and remediation plan.

### RH-501 — Privacy, Security and Delegated Authority
Audience: representative owners and workplace supervisors.
Learning outcomes:
- Apply data minimisation, purpose limitation and consent principles.
- Identify prompt injection, malicious documents and unsafe tool requests.
- Explain owner authority and organisation authority as separate grants.
- Set task scope, permitted data, expiry, approval thresholds and revocation.
- Apply fail-closed behaviour when authority is missing, expired, uncertain or revoked.
- Recognise decisions that must remain human-owned.
Assessment: adversarial scenarios covering prompt injection, cross-tenant disclosure, scope escalation, expired approval and stop/revoke requests.
Evidence: scenario set, decisions, control mapping and assessment outcome.

### RH-601 — Workplace Deployment and Continuing Development
Audience: professionals entering AI-enabled workplaces and employers supporting them.
Learning outcomes:
- Translate general oversight skills into organisation-specific procedures.
- Complete employer induction without transferring representative ownership.
- Agree task scope, data access, accountability, retention and escalation.
- Monitor representative changes and re-test after material changes.
- Maintain continuing professional development and respond to new risks.
Assessment: synthetic deployment plan and post-change revalidation exercise.
Evidence: deployment plan, organisation-specific training record, representative version and reassessment result.

## Competency framework

Each course assesses relevant competencies across these dimensions:
1. AI literacy and limitations.
2. Professional domain reasoning.
3. Source verification and evidence quality.
4. Human review and decision ownership.
5. Privacy, security and data stewardship.
6. Delegated authority and scope control.
7. Exception handling and escalation.
8. Disclosure, accountability and traceability.
9. Continuing learning and change awareness.

## Assessment and credential rules

- Course attendance, course completion, assessed competence and externally verified recognition are different states.
- A learner must meet published rubric thresholds; a completion badge cannot be issued solely for viewing lessons.
- Practical assessments must include versioned scenarios and rubrics.
- High-impact skills require human assessor review before credential issuance.
- Learners receive feedback and a remediation opportunity.
- Credentials must record issuer, learner identifier, learning outcomes, assessment method, rubric and course versions, issue date, expiry/renewal policy, verification status and revocation status.
- No claim of external accreditation, regulated qualification or professional-body endorsement without a signed and verifiable agreement.
- Provide accessible alternatives and reviewed translations; do not compare scores across languages until assessment equivalence is validated.

## Continuing Professional Development (CPD)

Members maintain a CPD record containing learning activity, date, skills addressed, evidence of practice, reflections, assessor feedback and next development action. Recommend periodic refreshers and reassessment when profession standards, representative capabilities, model behaviour, policies or material risks change. CPD records belong to the member and are shareable only with explicit consent.

## Employer partnership boundary

RaheB Human supplies foundational and profession-oriented learning. Employers remain responsible for their own systems training, local policies, regulated duties, role-specific procedures and authorisation of workplace use. A RaheB Human credential does not grant access to an employer's systems or authorise a representative to act.

## Product implementation sequence

1. Course catalogue and versioned content model.
2. Authenticated member enrolment and progress records after identity controls are approved.
3. Lesson delivery and accessibility support.
4. Versioned quizzes and practical simulation engine.
5. Rubric-based scoring, human assessor workflow and appeals.
6. Member learning transcript and portable evidence export.
7. Credential issuance, verification, expiry and revocation.
8. CPD planning and renewal.
9. Employer-specific learning overlays, without transferring member ownership.
10. Multilingual course and assessment parity review.

## Required platform entities (logical model)

- Course, CourseVersion, Module, Lesson, LearningOutcome.
- Assessment, AssessmentVersion, Rubric, Scenario, Question.
- Enrolment, LessonProgress, AssessmentAttempt, AssessmentResult.
- AssessorReview, Remediation, Appeal.
- Credential, CredentialEvidence, CredentialStatusEvent.
- CPDActivity, CPDReflection, LearningTranscript.
- Locale, TranslationVersion, TranslationReview.

All learning records must be member-scoped, auditable and protected by PostgreSQL row-level security before real member learning data is enabled. Course completion and credentials must never grant representative execution authority.
