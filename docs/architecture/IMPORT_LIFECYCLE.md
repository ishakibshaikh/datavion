# Import lifecycle

Tracked uploads use the existing synchronous HTTP request and SQLite transaction. A reservation allocates status only. It starts no work and holds no file.

| Method | Path | Result |
| --- | --- | --- |
| POST | /api/import-jobs | 201 and a status record with an opaque job ID |
| POST | /api/import?job_id=ID | Submit multipart file once. The optional dialect query parameter and project response stay the same. |
| GET | /api/import-jobs/ID | Current status and the project ID after commit |
| DELETE | /api/import-jobs/ID | Request cancellation and return the resulting status |

The state advances from queued through validating, preparing, extracting and persisting. The successful terminal state is completed or completed_with_limitations. Errors produce failed. Queued cancellation is immediate. Active cancellation enters cancelling until extraction stops and its temporary workspace has been removed. A lock orders cancellation against the transition to persisting. Once persisting wins, the SQLite transaction can finish and a later cancellation leaves the result intact.

The status fields are id, state, bytes_received, bytes_processed, objects, diagnostics, project_id, error_code and elapsed_seconds. Bytes received count the file bytes copied from the multipart spool, excluding wire overhead. Bytes processed count decoded SQL bytes supplied by the bounded readers. Object and diagnostic totals populate once extraction returns. Direct catalog and SQLite operations have no decoded SQL file counter. The browser polls at 400 ms intervals after each response and displays an indeterminate indicator.

Cancellation is cooperative. It cannot interrupt initial multipart reception, a blocking file read, SQLite driver work, or an in-progress native converter call. Existing operation timeouts remain in effect. An HTTP rejection before the upload handler claims the job leaves the reservation queued until cancellation or expiry. Unknown or expired IDs return 404. A repeated start returns 409. Saturated status capacity returns 503. The original upload without a job ID is unchanged. Sample and live PostgreSQL imports still use their existing synchronous API.
