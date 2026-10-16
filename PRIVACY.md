# Privacy policy: past dev plugin for Dify

This policy describes the data that the past dev plugin for Dify sends and where it goes. The
plugin is published by past dev (https://past.dev).

## Summary

- The plugin sends the inputs of its tools to the past dev Memory API, and nothing else.
- past dev stores the data that Ingest sends, to build memory for your project.
- The plugin itself stores no data, keeps no logs of tool inputs or outputs, and has no analytics.

## What the plugin sends

The plugin sends data only when a Dify app runs one of its tools, or when you save the plugin
credentials.

| When | Data sent to past dev |
| --- | --- |
| You save the credentials | Your past dev API key, in the `Authorization` header of `GET /api/v1/audiences`. |
| Ingest runs | The content, and the label, occurred-at time, identity, audience, source ID, metadata and idempotency key that the app gives. |
| Recall runs | The query, the identity, and the time window, budget, limit and sort settings that the app gives. |
| Delete data point runs | The source ID. |

The API key goes with every call. When the app builder sets **Identity source** to
**Dify end-user ID**, the identity is the ID that Dify gives to the person who runs the app.

### Personal data

The plugin does not collect personal data on its own. But the content of a data point, its
metadata, an identity or a query can contain personal data, for example a name, an email address
or what a person said in a conversation. That depends on what your Dify app sends. If your app
sends personal data, you are responsible for a legal basis to process it and for telling your
users.

## Where the data goes

All data goes to one destination: the past dev Memory API at `https://api.past.dev`, or at the
HTTPS API host that you set in the plugin credentials if your company runs past dev in its own
cloud. All calls use HTTPS. The plugin calls no other service.

past dev stores and processes the data under its privacy policy:
https://past.dev/privacy

The past dev privacy policy tells how long past dev keeps data. To delete one data point and the
memory made from it, use the **Delete data point** tool or the API
(`DELETE /api/v1/data-points/{sourceId}`). For other requests about your data, write to
louis@past.dev.

## What Dify keeps

Dify stores the plugin credentials (your API key and API host) in your Dify workspace, and it can
keep tool inputs and outputs in its own run logs. The Dify privacy policy and your Dify
deployment settings apply to that data.

## Contact

louis@past.dev
