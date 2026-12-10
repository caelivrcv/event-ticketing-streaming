# Bundled third-party assets

The project MIT license applies to original project code. The following assets
retain their own licenses and upstream notices.

| Asset | Release | License and notices |
| --- | --- | --- |
| `bootstrap.min.css` | Bootstrap 5.3.3 | [MIT license](BOOTSTRAP-LICENSE); copyright header retained in the stylesheet |

Upstream sources:

- Bootstrap: <https://github.com/twbs/bootstrap/tree/v5.3.3>
- Swagger UI: <https://github.com/swagger-api/swagger-ui/tree/v5.18.2>
- Swagger UI distribution: <https://www.npmjs.com/package/swagger-ui-dist/v/5.18.2>

Swagger UI JavaScript and stylesheets are not included in this source tree.
The integrity-verified official `swagger-ui-dist@5.18.2` and `swagger-ui@5.18.2`
packages omit the generated dependency notices referenced by their bundle
headers. The same-version jsDelivr and unpkg notice URLs return 404. Those
notices have not been fabricated or reconstructed, and no alternate-version
Swagger assets have been substituted.

The retained [Apache 2.0 license](SWAGGER-LICENSE) and verbatim
[upstream NOTICE](SWAGGER-NOTICE) identify Swagger UI 5.18.2 assets present in
repository history. They were verified against the official 5.18.2 npm package;
the NOTICE also matches the tagged upstream source:
<https://raw.githubusercontent.com/swagger-api/swagger-ui/v5.18.2/NOTICE>.
The current API reference is original server-rendered HTML generated from the
application's OpenAPI schema and uses no third-party JavaScript.

The original synthetic WebM fixture is distributed separately under its
[CC0 dedication](../../../fixtures/media/LICENSE.txt), with its
[SHA-256 checksum](../../../fixtures/media/SHA256SUMS).
