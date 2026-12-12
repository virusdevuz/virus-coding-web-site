# Teacher dashboard

## Roles

The existing `student`, `teacher` and `administrator` roles remain intact.
Teacher access is checked server-side through `is_teacher`; becoming a teacher
still requires the existing application/administrator approval. A teacher
never automatically receives staff/superuser rights.

## Teacher cabinet

`/teacher/classes/` provides class creation, invite-code rotation/revocation,
student lists, course attachment, assignments (lesson/quiz/coding/custom),
deadlines, submissions, grading/comments, class announcements and CSV export.
Each class has a gradebook with bulk grading, a daily attendance register and
reusable assignment templates. Teacher-level analytics show class average,
submission/completion rate and student-level percentages.
All teacher queries are scoped by `teacher_uuid=request.user.uuid`.

## Student cabinet

`/classes/` lists memberships; `/classes/join/` accepts the ten-character
invite code. Students can see only their own classes, assignments and results.
Teacher emails, IPs, passwords, OAuth tokens and other students' grades are not
exposed.

## Assignments and XP

Submissions store a text/code answer and a private teacher grade. Grading awards
repository-native XP idempotently through the existing `award_xp` service and
sends a notification. Quizzes/lessons remain linked by UUID/FK to the existing
course curriculum; no second quiz/coding system is created.

## Account deletion

`anonymize_deleted_user` removes the user's class memberships and assignment
submissions. If the deleted user owns classes, those classes and their
assignments/announcements are removed. No uncontrolled teacher-student chat is
added.

## Tests

`tests.test_major_features.ClassroomTests` covers creation, joining, teacher
isolation, student isolation, submission/grading, CSV export and account
deletion cleanup.
