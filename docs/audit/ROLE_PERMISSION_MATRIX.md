# Role & Permission Matrix

| Capability | Patient | Unverified Doctor | Verified Doctor (MFA) | Admin (MFA) |
| --- | --- | --- | --- | --- |
| Own health workspace, labs, meds, docs | Allow | Deny (`403`) | Deny (`403`) | Deny (`403`) |
| Book/cancel own appointments | Allow | Deny (`403`) | Deny (`403`) | Deny (`403`) |
| Approve/complete appointments & issue Rx | Deny (`403`) | Deny (`403`) | Allow (assigned patients) | Deny (`403`) |
| View shared patient EHR & add notes | Deny (`403`) | Deny (`403`) | Allow (active consented grant only) | Deny (`403`) |
| Approve doctors, manage roles, view audit | Deny (`403`) | Deny (`403`) | Deny (`403`) | Allow |
