# Collectors

Keep online access here and offline interpretation in the corresponding Python package. A collector handles authentication in the user's browser, pagination, privacy exclusions and delivery of a complete file. The file is the only dependency between the two. Archive the delivered bytes before interpretation. Never send session state, request headers, arbitrary response bodies or unknown widget contents to disk.

Use one script per source in browser/. Other runtimes can get their own directory when needed. Put cross-language tests in tests/test_collectors.py at the repository root. Keep reader tests, historical fixtures and user runbooks in the parser package. Steam, Google Play and Humble moved without changing their legacy formats. Humble still shapes some records during collection. Blinkit is the first versioned capture.

## Blinkit v2

The JSON envelope uses format `infinparse.blinkit`, integer version 2, unknownList (unrecognised list widget count) and orders in source order. Each order has header (id, cart_id, status and subtitle), extra (additional list entries) and widgets in detail order. Each retained widget has type, fields containing selected text slots, and extra counting unrecognised direct data fields. Product titles, quantity and price strings, bill labels and amounts, order placement text and an allowlisted payment method are retained. Other widgets become excluded or unrecognised markers. Unknown payloads and contact details cannot be recovered from the download. Keep the file private.

Coverage describes those captured slots only. It cannot prove server completeness, detect all changes inside nested metadata or make a page outside the response observable. Identity is not established by this file. Unknown widgets or extra fields produce warnings. Invalid layouts, duplicate IDs and conflicting totals block the batch. The reader leaves incomplete dates unresolved. Reprocessing a capture can improve interpretation of retained text. A newly supported field that was excluded requires a new capture.

For a breaking change add a new version, support old files in the reader and run fictional capture-to-reader tests before updating the browser script. Keep exports and secrets outside Git. Do not attach order history to bug reports.
