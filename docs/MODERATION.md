# Moderation and reports

The existing `Report`, chat mute and audit systems remain the source of truth.
The report model supports lesson/quiz/coding/site targets, threat/bullying,
content error and technical reasons, plus severity (`low`, `medium`, `high`,
`critical`). Report entry points are available on lesson, quiz, coding-task,
chat and Q&A pages; the endpoint validates target/reason values and rejects
external `next` redirects. Admin report filters include status, severity and
text search.

Moderators can warn/notify, delete messages, mute chat users, resolve or dismiss
a report and record a resolution note. Reports can be assigned to a moderator;
each creation, assignment and status change is kept in `ReportEvent` history.
Decisions write `AuditLog` entries. Report resolution sends a notification to
the reporter without exposing moderator identity. Reporter identity is not
shown to the accused user.

Chat supports `@username` mentions (notification + highlight), typing indicators,
batch flag approval/deletion and private attachment downloads. Attachments are
limited to 5 MB and a small extension allowlist, stored under
`PRIVATE_MEDIA_ROOT`, and served only after a room access check with
`Content-Disposition: attachment`.

Evidence and reporter details are limited to authorized control-panel users.
Report rows are retained subject to normal moderation/account policies. Account
deletion removes the user's chat messages and message requests and anonymizes
report authorship, audit-log actor fields and announcement authorship while
keeping moderation/audit history intact. Repeated-report and spam controls
remain at the endpoint/service layer; a report count alone never triggers an
automatic ban.

The system intentionally does not build a second chat-mute mechanism: existing
`ChatMembership.muted_until`/moderation paths are reused. Do not add uncontrolled
teacher-student private chat as part of reports.
