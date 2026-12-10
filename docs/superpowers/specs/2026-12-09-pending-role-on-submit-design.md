# Pending Application role on submission

## Intent

In `tmh_dev`, grant `Pending Application` only after a completed application has been recorded. The role lets applicants see and write in `#pending-applications` and, under the copied source permissions, see `#check-in`. Staff can mention the role. Production stays unchanged while the behavior is tested.

## Approaches

- **Selected: default-off environment flag.** Set `ASSIGN_PENDING_ROLE_ON_SUBMISSION=1` only in the dev host's private `.env`. The same code can later be enabled in production deliberately.
- Guild-ID condition: hardcode the dev guild in application logic. This would require a code change to promote the behavior to production and couples the application code to a particular test server.

## Behavior

- Apply the role after the review card and application record are saved, for both the Discord DM form and control API submission path. Do not grant it on join, captcha completion, or form opening.
- Publish the review card without active buttons first. Enable its buttons only after recording and the role attempt, so a fast staff decision cannot race with the grant. If button activation fails, keep the saved submission and warn staff.
- If the member already has the role, do nothing. Resolve the configured role by ID. If the member or role is missing or Discord rejects the grant, keep the submitted application and report the role problem to staff; do not tell the applicant the application failed.
- Existing approval and denial logic removes Pending Application. The flag defaults off, and only the dev VM sets it on.
- Preserve the current dev channel permissions: Pending Application can view `#pending-applications` and `#check-in`; `@everyone` cannot view `#pending-applications`. Staff has the permission needed to mention the role.

## Evidence and limits

The dev bot role is position 106 and Pending Application is position 61. Live channel overwrites deny `@everyone` View Channel and allow Pending Application View Channel on `#pending-applications`; base permissions allow Send Messages. The role is not mentionable to everyone, while Staff has Mention Everyone. A test application in dev must verify the actual grant and channel access; production is not part of that test.
