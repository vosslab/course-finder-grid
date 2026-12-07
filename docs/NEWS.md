# News

## Unreleased

### Highlights

- Version 26.12 is in development and has not been packaged or tagged.
- Compare course offerings across matching semesters with an Excel report that
  shows missing, returning, and changed sections.
- Configure independent Spring and Fall 2027 email reports, recipients, course
  lists, baselines, and labeled workbook attachments in YAML.
- Schedule workbooks now omit empty tabs and retain letter-suffixed course and
  alphabetic section labels.

## v26.09 - Unreleased

### Highlights

- The email scheduler now uses the native `CourseFinderMailer` helper for
  bounded Mail delivery and explicit macOS authorization.
- Startup verifies that the daemon can deliver email before it begins recurring
  reports, and the normal `cfmail` tmux session is easy to find and attach.

### Upgrade notes

- If macOS asks, allow `CourseFinderMailer` to automate Mail before relying on
  scheduled reports.
