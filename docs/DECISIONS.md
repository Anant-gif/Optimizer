# Decision log | 14 December 2026

| Status | Decision | Reason and implications |
|---|---|---|
| Confirmed | Manufacturer offer is the intervention | Retailers can change consumer prices independently. ASP alone cannot attribute funding. |
| Confirmed | SKU × retailer decisions, usually monthly or campaign-based, planned through next quarter | Score daily demand while comparing feasible campaign calendars. |
| Confirmed | Separate straight discounts and bonus packs | A bonus can change price per diaper without changing pack price. |
| Implemented | Independent Python library, Pydantic, YAML and JSON Schema | Work agent can map actual fields privately. Python validation covers constraints beyond JSON Schema. |
| Implemented | One batch per country/category/currency and plan alternative | Avoid adding incompatible units or duplicating daily keys. |
| Implemented | Separate Sellout and Plan | Observations cannot be supplied as extra plan columns. Source timing still needs checks. |
| Proposed | Compare one pooled model per related category with simpler benchmarks | Share evidence across sparse SKU histories while keeping units interpretable. |
| Proposed | Compare regular-price methods before choosing one | The company's existing method has not been inspected. |
| Deferred | Profit optimization after finance reconciliation | Margin definitions and budget policy are open. |
| Deferred by owner | Market-share optimization | Retain country objectives. No share denominator or market model is required for discovery. |

The examples use DEMO, INR, packs, diaper pieces and tissue kilograms for illustration. No real mapping or causal estimate has been verified.
