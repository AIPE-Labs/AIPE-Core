# Proposal 0002: one access contract for AIPE data servers

Status: draft for the owner's decision. Nothing here is implemented. If accepted it
becomes `contracts/database-contract.md` v0.2 and two schemas in a later Core release.

## Problem

The storage formats of AIPE-Magnetics-Database and AIPE-Semiconductor-Database are
sound. The access layer is where an agent loses time. Measured by the planning session
on 2026-12-02 against Magnetics-Database main after 0.4.0 and Semiconductor-Database
3.3.0 (not re-measured for this draft):

| # | Finding |
| --- | --- |
| 1 | Answers are large and cannot be narrowed: `material_view("TDK N87")` 28 kB, `list_devices(technology="SiC_MOSFET")` 46 kB for 182 identity rows. Comparing ten materials costs about 70 000 tokens |
| 2 | No search by engineering parameter for devices; 163 model records carry no ratings; the 19 datasheet "candidate" records are separate devices that nothing joins to their model record |
| 3 | Axis summaries include model guard rows (junction temperature to 1173 K, bus voltage from -100 V) |
| 4 | One question, six answers: N87 core loss at 100 kHz returns six tables from four sources with no default |
| 5 | Unit trap: tables in K, stored equation text in degC; coefficients keep upstream names |
| 6 | Near-miss names fail without candidates ("N 87", "C3M0040120") |
| 7 | Two dialects: tool names, argument shapes, id shapes, data-class words, rights |
| 8 | Both need a clone and an install; no `llms.txt`; one repository has no `AGENTS.md` |

Core's database contract v0.1 states principles (provenance, rights, no fabrication) but
no access conventions, so each server grew its own.

## Decisions

Each point: what is **required** (a server is not conformant without it), what is
*recommended*, the alternatives considered, and the cost.

**a. Two-level answers.** Required: every entity has a **card** of at most 4 kB of
compact JSON (target 3 kB, about 700 tokens) and **detail** in named sections on request.
Every list returns rows of at most 400 bytes, with `fields`, `limit` (default 20, at
most 100), `cursor` and `total`. A card holds identity and aliases, class, key parameters
with conditions, data class and review status, an inventory of the data that exist with
their valid ranges and uses, rights status, review status, and pointers to detail.
Alternatives: field selection alone (the agent must already know the schema);
free-text summaries (not reproducible). Cost: one card builder per database.

**b. Search by engineering parameter.** Required: `find` filters on the key parameters
of the domain with `min`/`max`/`equals`. Key parameters are fixed by this contract:

| Domain | Key parameters |
| --- | --- |
| Switch or diode | technology, package, `blocking_voltage`, `on_resistance` or `forward_voltage` (with conditions), `continuous_current` (with case temperature), `junction_temperature_max`, `thermal_resistance_junction_case` |
| Magnetic material | class, `usable_frequency` range, `saturation_flux_density` (with temperature), `core_loss_density` at the reference point 100 kHz, 0.1 T, 373.15 K sinusoidal (or the nearest stated point, with its conditions), `initial_permeability`, `curie_temperature` |

A parameter without a value is `{"status": "missing"}`. Nothing is inferred from a part
number. A filter excludes entities with a missing value and the answer says how many
were excluded. Cost: the semiconductor model records need ratings, which can only come
from joining them to a datasheet record (point c), not from parsing names.

**c. One entity, several sources.** Required: a part or material is one **entity** with
a stable id; each source is a **record** under it. Where several records give a value,
the server picks by a stated order and shows what it did not pick: `record` (the one
chosen), `sources` (how many), `spread` (min and max) and `disagreement: true` when the
spread exceeds 10 % of the chosen value. Default order: review status (`reviewed` before
`unreviewed`; `rejected` never), then data class (`measured`, `manufacturer_datasheet`,
`manufacturer_model`, `digitized`, `derived`, `synthetic`), then newest revision. A
caller overrides it with `prefer`. Alternatives: return everything (today: the agent
picks arbitrarily); average the sources (produces a value no source states). Cost:
semiconductor merges `candidate_*` and model records under one entity; magnetics groups
tables by material and quantity.

**d. Validity.** Required: a reported range is the range the source data cover. Guard
and extrapolation rows are excluded from cards and summaries and labelled
`role: "guard"` where detail shows them. `get_values` outside the valid range is an
`out_of_range` error unless the caller sets `extrapolate`, and then the answer is marked.

**e. Vocabulary and shapes.** Required now, defined once in Core (from
AIPE-Semiconductor-Database `docs/conventions-comparison.md`; proposals 1 and 6 are
already in Core 0.2.0):

| Proposal | Becomes |
| --- | --- |
| 3 data class | `measured`, `manufacturer_datasheet`, `manufacturer_model`, `digitized`, `derived` (with sub-kind), `synthetic`, per value |
| 4 statistic | `typical`, `minimum`, `maximum`, `mean`, `median`, `standard_deviation`, `unspecified` |
| 5 rights | `{owner, license, redistribution_allowed, commercial_use_allowed, status}`; `null` never means allowed |
| 7 review | `review_status`: `unreviewed`, `reviewed`, `rejected`; separate `contribution_status` |
| 8 conditions | Domain-specific names; values are Core quantities; temperatures in K; `duty_cycle` in [0, 1] |
| 9 identifiers | Entity and record ids follow the Core id pattern; a URN per record revision |

*Recommended*, not required: proposal 2 (`original` and `uncertainty` on a quantity).
Equations are structured, never prose: `{"form": "steinmetz", "variables": {"temperature":
{"unit": "K"}, ...}, "coefficients": {"k": {...}, "alpha": {...}}}` with snake_case
names and SI variables. A model published in degC is converted on import, or its
variable unit is declared in the structure; prose may accompany it as `description`.

**f. One tool surface.** Required: the same six tools, argument shapes and error shape
on every data server, as Python functions and as MCP tools.

| Tool | Arguments | Returns |
| --- | --- | --- |
| `summary` | | Counts, kinds, key parameters, dataset revision, schema versions |
| `find` | `kind`, `text`, `where`, `fields`, `limit`, `cursor` | Rows, `total`, `excluded_missing`, `next_cursor` |
| `get_card` | `id` or name | The card |
| `get_detail` | `id`, `sections` | Named sections only |
| `get_values` | `id`, `quantity`, `at`, `prefer`, `extrapolate` | Values with the record used, conditions, validity |
| `provenance` | `id` or record id | Sources, artifacts, rights, review history |

Conditions are Core quantities (`{"junction_temperature": {"value": 398.15, "unit":
"K"}}`, ranges as `{"min", "max"}`). *Recommended*: also accept strings such as
`"100 kHz"`. Names are matched after normalising case, spaces, punctuation and a
manufacturer prefix. Every error is `{"error": {"code", "message", "candidates": [{"id",
"name"}], "hint"}}` with codes `not_found`, `ambiguous`, `out_of_range`, `missing_data`,
`invalid_argument`. Cost: both servers rename tools; old names stay as aliases for one
release.

**g. Reach without installation.** Required: a static, versioned, read-only API built
with the data and served over HTTPS by the Pages site of each database:
`api/v1/meta.json`, `api/v1/index.json` (rows; split into files of at most 200 kB),
`api/v1/<kind>/<id>.json` (the card), detail sections under 50 kB as further files, and
`llms.txt` at the site root naming these and the tool surface. The explorer for people
reads the same files, and a test asserts that a static card equals `get_card`, so the
two cannot drift. Tables and curves above 50 kB stay out; the card points to them
(`{"kind": "huggingface", "config": ...}` or the MCP `get_values`). Filtering happens in
the client: an index of a few hundred rows is tens of kilobytes. Also required: an
`AGENTS.md` at the repository root. *Recommended*: the installed package finds its data
without an environment variable.

**h. What a data server does not do.** Required: no evaluation at an operating point
(loss, temperature rise). The card names the capability that evaluates, by its Registry
id in `evaluated_by`. Evaluation code that lives in a database repository today is a
design capability, not a data-server tool.

## Migration

| | AIPE-Magnetics-Database | AIPE-Semiconductor-Database |
| --- | --- | --- |
| a | Card from `material_view`; split the 28 kB answer into sections | Card from `get_device`; rows of `list_devices` get `fields` and paging |
| b | Derive key parameters from existing tables at build time | Ratings for model records through the entity join; `find` over them |
| c | Group the six N87 loss tables under one quantity with default and spread | Merge `candidate_*` with the model record of the same part |
| d | State table ranges as valid ranges | Mark guard rows; summaries from `get_values` defaults |
| e | Fix data-class words and `$id`s; structured equations in K; rename coefficients | Rename `checksum`/`format`/`size`; enum for `review_status` |
| f | `list_materials`, `get_material`, `find_measurements`, `get_table` become aliases | `list_devices`, `get_device` become aliases; `where` already close |
| g | Static API and `llms.txt` on the existing Pages build; root `AGENTS.md` | Static API and `llms.txt`; data found without `AIPE_DEVICES_DATA` |
| h | Nothing to move | Loss and screening services stay, declared as a design capability |

Core would add: the vocabulary of point e in `common.schema.json`, `entity-card` and
`data-error` schemas, the contract text, and *recommended* a conformance check that both
servers run in CI against their own six functions.

## Worked examples

The values below show the shape. They are typical published figures entered by hand for
this draft, not records of either database; a server fills a card from its own records.

Material card, 2.5 kB as compact JSON (about 650 tokens; the same material costs about
7 000 tokens today):

```json
{"kind": "magnetic_material", "id": "material.tdk-n87", "name": "N87", "manufacturer": "TDK",
 "aliases": ["EPCOS N87", "N 87"], "class": "MnZn ferrite", "dataset_revision": "0.4.0",
 "key": {
  "usable_frequency": {"min": {"value": 25000, "unit": "Hz"}, "max": {"value": 500000, "unit": "Hz"},
    "data_class": "manufacturer_datasheet", "review_status": "unreviewed", "record": "record.tdk-n87.datasheet-2023"},
  "saturation_flux_density": {"value": 0.39, "unit": "T", "statistic": "typical",
    "at": {"temperature": {"value": 373.15, "unit": "K"}, "field_strength": {"value": 1200, "unit": "A/m"}},
    "data_class": "manufacturer_datasheet", "review_status": "unreviewed", "record": "record.tdk-n87.datasheet-2023", "sources": 1},
  "core_loss_density": {"value": 375000, "unit": "W/m^3", "statistic": "typical",
    "at": {"frequency": {"value": 100000, "unit": "Hz"}, "flux_density_peak": {"value": 0.2, "unit": "T"},
           "temperature": {"value": 373.15, "unit": "K"}, "waveform": "sinusoidal"},
    "data_class": "manufacturer_datasheet", "review_status": "unreviewed", "record": "record.tdk-n87.datasheet-2023",
    "sources": 4, "spread": {"min": {"value": 330000, "unit": "W/m^3"}, "max": {"value": 410000, "unit": "W/m^3"}},
    "disagreement": true},
  "initial_permeability": {"value": 2200, "unit": "1", "statistic": "typical",
    "at": {"temperature": {"value": 298.15, "unit": "K"}}, "data_class": "manufacturer_datasheet",
    "review_status": "unreviewed", "record": "record.tdk-n87.datasheet-2023", "sources": 1},
  "curie_temperature": {"status": "missing"}},
 "data": [
  {"quantity": "core_loss_density", "records": 6, "data_classes": ["measured", "manufacturer_datasheet"],
   "valid_range": {"frequency": {"min": {"value": 25000, "unit": "Hz"}, "max": {"value": 1000000, "unit": "Hz"}},
                   "flux_density_peak": {"min": {"value": 0.025, "unit": "T"}, "max": {"value": 0.3, "unit": "T"}},
                   "temperature": {"min": {"value": 298.15, "unit": "K"}, "max": {"value": 393.15, "unit": "K"}}},
   "uses": ["loss_estimation"]},
  {"quantity": "bh_curve", "records": 2, "data_classes": ["manufacturer_datasheet"],
   "valid_range": {"temperature": {"min": {"value": 298.15, "unit": "K"}, "max": {"value": 373.15, "unit": "K"}}},
   "uses": ["saturation_check"]},
  {"quantity": "complex_permeability", "records": 1, "data_classes": ["manufacturer_datasheet"],
   "valid_range": {"frequency": {"min": {"value": 10000, "unit": "Hz"}, "max": {"value": 10000000, "unit": "Hz"}}},
   "uses": ["small_signal"]}],
 "rights": {"status": "not_established", "license": null, "redistribution_allowed": null},
 "review_status": "unreviewed", "evaluated_by": ["aipe.magnetics-design"],
 "detail": {"sections": ["records", "loss_models", "bh_curves", "permeability", "provenance"],
            "tables": {"kind": "mcp", "tool": "get_values"}}}
```

Device card, 2.8 kB (about 700 tokens). Key parameters have the same shape as above;
shown abridged:

```json
{"kind": "semiconductor_device", "id": "device.wolfspeed-c3m0040120k", "name": "C3M0040120K",
 "manufacturer": "Wolfspeed", "aliases": ["C3M0040120"], "class": "SiC MOSFET", "package": "TO-247-4",
 "key": {
  "blocking_voltage": {"value": 1200, "unit": "V", "statistic": "maximum", "data_class": "manufacturer_datasheet",
    "review_status": "unreviewed", "record": "record.wolfspeed-c3m0040120k.datasheet", "sources": 1},
  "on_resistance": {"value": 0.04, "unit": "Ohm", "statistic": "typical",
    "at": {"junction_temperature": {"value": 298.15, "unit": "K"}, "gate_voltage_on": {"value": 15, "unit": "V"},
           "drain_current": {"value": 40, "unit": "A"}},
    "data_class": "manufacturer_datasheet", "review_status": "unreviewed", "record": "record.wolfspeed-c3m0040120k.datasheet",
    "sources": 2, "spread": {"min": {"value": 0.04, "unit": "Ohm"}, "max": {"value": 0.042, "unit": "Ohm"}},
    "disagreement": false},
  "continuous_current": {"value": 66, "unit": "A", "statistic": "maximum",
    "at": {"case_temperature": {"value": 298.15, "unit": "K"}}, "...": "..."},
  "junction_temperature_max": {"value": 448.15, "unit": "K", "statistic": "maximum", "...": "..."},
  "thermal_resistance_junction_case": {"status": "missing"}},
 "data": [
  {"quantity": "turn_on_energy", "records": 1, "data_classes": ["manufacturer_model"],
   "valid_range": {"junction_temperature": {"min": {"value": 298.15, "unit": "K"}, "max": {"value": 448.15, "unit": "K"}},
                   "dc_bus_voltage": {"min": {"value": 600, "unit": "V"}, "max": {"value": 800, "unit": "V"}},
                   "drain_current": {"min": {"value": 5, "unit": "A"}, "max": {"value": 60, "unit": "A"}}},
   "uses": ["switching_loss"]},
  {"quantity": "turn_off_energy", "...": "..."}, {"quantity": "voltage_drop", "...": "..."}],
 "missing": ["capacitance", "gate_charge", "safe_operating_area", "reverse_recovery"],
 "rights": {"status": "not_established", "license": null, "redistribution_allowed": null},
 "review_status": "unreviewed", "evaluated_by": ["aipe.semiconductor-database/loss"],
 "detail": {"sections": ["records", "ratings", "characteristics", "thermal", "provenance"],
            "tables": {"kind": "mcp", "tool": "get_values"}}}
```

A list row for the same device is about 300 bytes (`id`, `name`, `manufacturer`, `class`,
`package` and the key values with units), so 182 SiC MOSFETs are about 55 kB in full and
6 kB for a first page of 20.

An error for a near-miss name:

```json
{"error": {"code": "not_found", "message": "No device named 'C3M0040120'",
           "candidates": [{"id": "device.wolfspeed-c3m0040120k", "name": "C3M0040120K"},
                          {"id": "device.wolfspeed-c3m0040120d", "name": "C3M0040120D"}],
           "hint": "Call get_card with one of the candidate ids"}}
```

## Open questions for the owner

1. Default order in point c puts a reviewed measurement before a datasheet value. Should
   a manufacturer's guaranteed limit (`statistic: maximum`) ever be replaced by a
   measurement? Proposed: no; the order applies within one statistic.
2. The reference point for core loss (100 kHz, 0.1 T, 373.15 K) suits power ferrites. A
   class-specific reference point may be needed for powder cores and nanocrystalline
   material.
3. Whether the conformance check lives in Core (one more thing for Core to carry) or in
   AIPE-Registry (which already validates manifests).
4. Which Core release carries this: the vocabulary changes the databases' schemas, so
   they need a major version on their side.
