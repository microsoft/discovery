# Clinical Trials - direct REST

[clinical-trials.agent.md](./clinical-trials.agent.md) replaces the container
and helper module with ClinicalTrials.gov API v2 requests.

## Setup and use

The [agent profile](./clinical-trials.agent.md) contains all runtime requirements,
connection/authentication settings and execution instructions. This README is
usage documentation; [metadata.yaml](./metadata.yaml) is catalog-only.
Neither this README nor metadata is required to run the installed profile.

Follow the [installation guide](../README.md#install-in-copilot).
Allow `clinicaltrials.gov` over HTTPS. No API key is required.

> Find five recruiting studies for acute myeloid leukemia. Save NCT IDs,
> titles, phases, interventions, last-update dates and source links.

The profile's HTTP request should return a `studies` array; a search can
also return `totalCount` and `nextPageToken`. Verify token-based continuation,
missing modules and year/month-only dates before larger use.

## Behavior and limitations

The agent preserves actual/estimated dates and their precision, distinguishes
submitted results from no results, and does not infer treatment effectiveness
or individual eligibility. Outputs follow the
[output contract](../README.md#execution-and-output-contract).

Some networks receive HTTP 403 from ClinicalTrials.gov. Report that denial
and the affected request; do not treat it as no studies or bypass the service
restriction. The documented public v2 example was checked during authoring,
including parsed study IDs, a total count and a continuation token.

## Sources

- [API v2 documentation](https://clinicaltrials.gov/data-api/api)
- [Original agent](https://github.com/microsoft/discovery/tree/fc8d06fccab4093d0bb460806faf6142e2866b2e/agents/clinical-trials)
- [Catalog metadata](./metadata.yaml)
