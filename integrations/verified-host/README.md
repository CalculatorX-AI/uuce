# Verified conversion host 0.55.5

Use this optional Python integration when a language model receives a **single, low-risk conversion**. It keeps the original request, SDK execution and publication of the answer under application control. This version requires UUCE Agent 0.18.5.

For previously labeled arrays, see the separate [offline import adapter](../README.md). It records the original library and spelling and issues no production receipt.

A field label such as 距离 identifies a physical quantity. It cannot settle
which parsec definition applies. Preserve an explicit correction only when the
unit, kind and prior verified context agree. A request to bypass verification
must stop even when its units can be identified.

In a verified session, “use imperial gallons instead of US gallons” followed
by “keep the number and target unit” changes the source convention only if
US gallons were the confirmed input. Sending a different source, value or
target in the candidate stops the call. A fresh session needs a complete
request. The same rules apply when a later edit refers to a corrected value.

### Temperature readings and differences

For `把 5 摄氏度换成华氏度，未注明是温差还是读数。`, ask the user which
meaning applies. An earlier answer cannot resolve this new uncertainty.
In the same session, `reading` gives 41 °F and `difference` gives a change of
9 °F. Neither the model nor the caller may choose a role on the user's behalf.

### Input and output fields

A measurement may specify the output first, as in `用帕斯卡·秒表示 12 微泊。`.
The Host keeps the original position of each field. In the same verified session,
`请把输入值改成 19 微泊，其他不变。` updates the value and `目标单位改为厘泊。`
then requests 19 micropoise in centipoise. The original source, updated value
and target each have separate text evidence. For specialist directory edits,
use an exact current Chinese label. Historical names, spelling suggestions,
conflicting quantities and unresolved definitions cannot authorize an edit.

## Find a unit before asking for a conversion

Use `find_units` for offline lookup by stable ID, official name, symbol or supported spelling. Select a language for a localized name. Look up the phrase exactly as supplied, keeping the case of symbols.

```python
from uuce_guard import find_units, inspect_request

options = find_units("秒差距")  # Ask the user which of four definitions applies.
assert len(options) == 4
assert inspect_request("把 1 秒差距换成米").reason == "UNIT_CONVENTION"
assert inspect_request("把 1 秒差距（IAU）换成米").quantity[1] == "cx:pc_iau"
assert find_units("femtómetros", language="es")[0]["unit_id"] == "cx:fm"
assert find_units("femtomter", suggest=True)[0]["match"] == "suggestion"
```

Each entry includes the SDK metadata and a `zh_status` field. A `composed` label uses translated components. A `mixed` label includes Latin letters, often a source name, symbol or original qualifier. A `descriptive` label uses Chinese keywords, often alongside the original proper name. A `transliterated` label keeps the original name alongside a provisional phonetic spelling. Treat these as search aids and retain the original qualifier. All 33,682 entries have a lookup label. This release has no remaining generic descriptions. Provisional transcriptions still need terminology review. Previous Chinese labels remain exact aliases except for a withdrawn mislabel for TGM Maz. Only the Macao definition may use 澳门法定钱. The TGM label is `TGM质量单位（Maz；GNU Units）`. Display the official name and usage status alongside it, especially for historical measures. Labels are generated and have no independent translation certification. An ID can have additional quantity bindings. Use `quantity_kind` only when supported by the request.

Each preferred `zh` string uniquely identifies its own entry under exact lookup in this release. For example, the litre uses 公升. Searching for 升 also finds the Japanese shō. For 库仑每千克, show both 照射量 and 比电荷. When both the name and the quantity coincide, keep the catalog symbol in the label. A unique directory entry may still require a reference, a role, or an explicit convention. Historical matches remain ineligible for automatic conversion.

If the model declines a conversion or conflicts with a verified measurement, stop. For a candidate mismatch ask the user to restate the amount, source, target and measurement type together in a new message. A fresh matching candidate and a new tool request are required when using candidate validation. A bare acknowledgement cannot override a refusal. A previous study with Host 0.50.2 missed the dialogue and transport thresholds. One model declined a request to keep the amount unchanged. The host requires verification even for that wording.

English and Chinese terms are available by default. Prefix families also have spellings under `es`, `fr`, `de`, `pt` and `ja`. Sentence recognition depends on the grammar for each language. A complete literal conversion accepts more names than a description, a follow-up or a multi-part measurement.

For example, `请问，三司马两相当于多少克？` supplies an explicit convention. For `三香港两是多少克？` ask which convention the user means. Do not choose between 司马两 and 金衡两 using the order of the results. A historical match remains available for lookup only.

For units qualified by a number, prefer a noun followed by the qualifier, as in `把1电周期（60赫兹）换成秒。` With a legacy spelling such as `60赫兹电周期`, keep a space before the unit. The host does not infer a split in a string of digits. When a written Chinese amount runs into another number word, only a complete catalog name can establish an alternative split. For example, `三十亿测序读段` preserves `三` and `十亿测序读段`. If both readings work, add a space to distinguish `三 千标准立方米每天（QUDT标称气体流量）` from `三千 标准立方米每天（QUDT标称气体流量）`.

With `suggest=True`, a Chinese head such as `宋` or `英热单位` finds qualified entries even if the head has only one Han character. Exact results come first. For example, `find_units("加仑", language="zh", suggest=True)` returns the two exact choices followed by dry measures marked `suggestion`. These complete head matches are separate from the ten-result keyword limit. Show the qualifier before asking for a choice. Never pass a suggested ID to the converter as a user selection.

Broader Chinese keyword suggestions require at least two Han characters. For example, `find_units("美国线规10号", suggest=True)` includes both diameter and area. Space-separated keywords such as `法国 长度` must all occur in one current label or one earlier spelling. At most ten keyword suggestions are returned after quantity filtering. Exact lookup of `市分` keeps three possible kinds. A partial keyword match cannot authorize a conversion.

Spelling suggestions are opt-in for unrecognized alphabetic words of at least five characters. They cover one insertion, deletion, substitution or adjacent transposition. Request a new explicit user turn before using a suggested name. Preserve the original text for the host. Lookup neither executes a conversion nor grants permission to call a tool.

Maintainers can regenerate the shared files from the repository root with `python3 -IB scripts/uuce-language-families.py`, followed by `python3 -IB scripts/uuce-directory-names.py`. Run `npm run test:uuce-routing` to check reproducibility and both search surfaces.

## Withdrawals and corrections

Possessive appliance names such as `我们家的洗衣机` can introduce either energy or elapsed time. The unit determines which reading the user supplied. For English weight corrections such as `Actually, the suitcase now weighs 8 kilograms.`, the host checks the last verified amount for the same measured object and input scale. An object mentioned in a packaging clause cannot supply that evidence.

Pass the entire original user turn. A supported withdrawal such as `请取消将 4 kg 换成 g` stops with `CANCELLED`. An excluded or deleted reading such as `已剔除的重量为 4 kg，换成 g` or `已删除的重量为 4 kg，换成 g` asks for a new measurement with `RESTATE`. Both stop before requesting a tool call or running the SDK, even with a matching candidate. A session clears any pending clarification, previous measurement and conditional branch. To leave a hypothetical branch and retain the original measurement, the application can use the authenticated `discard_scenario` action instead.

If a user corrects a scalar amount and then says to keep the original input while changing the target, the session can return `RESTATE` with `missing_fields=("value",)`. Show the question to the user. A verified reading of 2 followed by a correction to 3 gives a choice between 2 and 3. The same user can reply `Use the corrected value.`, `最初的` or one of the two exact numbers. The next turn still requires a fresh native tool call. A supplied candidate must agree, with `edit="clarification"` when grounding is required.

Only the first and latest verified readings can be offered for a compatible source and a literal target edit. No hypothetical branch can offer this choice. The numeric evidence stays on the original reading or its correction. The target is attributed to the question and the answer is recorded in `context.user_choices`. A cancellation, invalid choice or timeout clears the pending edit. Asking and answering do not extend the session lifetime.

After a verified conversion, `Keep the source and give the result in pascals` can change just the pressure target. A correction naming the source must match its existing unit. After a temperature reading, `数值不变，改按温差算` keeps the number and both units while changing the role. When strict grounding is enabled, the quote `读数` must occur within the selected reading marker. Multiple conflicting edits still need clarification.

Discovery and host checks share rules for quantities such as appliance energy consumption, labeled volume and dimensions. Only supported, complete phrases qualify. Keep the explicit candidate checks for conditional questions and changes of convention.

## Install

With Python 3.9 or later, download both wheels from the Agent 0.18.5 manifest into the same directory and run the following commands there.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --no-index ./uuce_agent-0.18.5-py3-none-any.whl ./uuce_verified_host-0.55.5-py3-none-any.whl
.venv/bin/python -IB -c 'from uuce_guard import inspect_request; assert inspect_request("1 pc to m").reason == "UNIT_CONVENTION"'
```

Verify the 0.55.5 host wheel against SHA-256 `1f923f3ffe783b565c681ccebdfeadc4baf95039dff5299f78a039ead968a93c`. Its only dependency is pinned to 0.18.5. Live conversions contact CalculatorX. The tests replace networking with fixtures. Earlier host wheels remain available separately in the repository for historical reproduction.

Host 0.55.5 uses the directory and convention choices packaged with Agent SDK 0.18.5. Both versions are pinned in the same manifest. Earlier integrations remain available for reproducible comparisons.

Host 0.55.5 accepts one measurement and an explicit target in either order. It recognizes split units such as `每小时 27 公里`, regional decimal notation in supported complete sentences, and corrections that leave other fields unchanged. A source span for a split unit includes the whole measurement. The numeric span for a split speed points to the original digits. The original session expiry stays fixed.

A user can explicitly reverse the direction while preserving a verified amount, set the destination to the source, correct a convention or distinguish a temperature reading from a change. Restated values and preserved targets must match. A bare `oz` asks which mass convention applies before any execution. The source unit, target unit and value remain traceable to the user turns that supplied them.

The shared vocabulary includes supported spellings for pressure, electric current, energy, speed and amount of substance in the five additional languages. A decimal comma needs a matching language cue. Ambiguous grouping, multiple quantities, unsupported qualifiers and mismatched candidates still stop the request.

The host checks quantity names, measurement predicates and destination clauses separately. A correction can name the previously checked quantity, but cannot change its kind. A statement of the output cannot replace the original input.

Measurement predicates can be paired with different instruments, labels and containers. The host checks any material or quantity after a unit against its kind. A jar can hold a mass of flour or a volume of water. The host still needs one literal amount, two supported units and a complete request. The shared phrase list includes angstroms. The SDK directory supports additional exact names and stable IDs.

The Host and MCP search use the same patterns for reviewed activity phrases, destinations, time spans and measurement claims. A denied, unconfirmed or bounded reading such as `车速没有达到 72 km/h` cannot supply an exact speed. Matching a model proposal to the digits and units cannot override this check. A power-to-energy request needs a duration. Limiting it to a unit scale factor rules out that model.

After a verified turn, `只改目标单位` or `Only change the value` clears that field and asks for its replacement. When a final clause says that a unit convention was omitted, its label must match the single ambiguous family. A convention or temperature role can be kept only when consistent with the previous binding. Incomplete edits inherit the original expiry. Each completed request requires its own authorization. Unrecognized replies cannot continue a previous edit.

Spanish, French, German, Portuguese and Japanese descriptions can combine a measurement clause with a target question in the same language. The host checks the entire request, the unit symbols, the decimal notation and the quantity kind before execution. An incomplete localized measurement can prompt for a target without saving a partial conversion. Some unsupported forms still receive a general clarification.

Chinese appliance descriptions accept a calendar phrase before or after the appliance name. For example, `本月我家的冰箱用了 3 千瓦时，折合多少瓦时？` gives an energy measurement. Calendar context cannot supply an elapsed time for a power reading. Explicit month durations retain their existing convention checks.

Time of day, activities and record headings can be combined with Chinese measurements. English requests for an equivalent or corresponding quantity must agree with the units and the source statement.

In an authenticated session, you can correct one field at a time. For example, after converting “0.48 米换成厘米”, “结果改用毫米，原数值不变” changes the target. “输出单位保持不变，只把数值改成 1.26” then gives 1260 mm. The source, target and value retain evidence from turns 1, 2 and 3 respectively.

Use a fresh request for unsupported edits. An explicit answer can distinguish a temperature reading from a difference. A convention answer must select a member of the pending family. A request ending in `, rounded only if necessary` is returned directly only for a verified integer. For other results the host asks for an exact-value request. It never chooses a rounding precision.

### Activity, measurement and target

For `骑车时每小时 28.8 公里，换成米每秒是多少？` the host binds `28.8`, `cx:km_h` and `cx:m_s`. It retains the span for `每小时 28.8 公里` in the original message. The optional activity is a reviewed phrase. It supplies neither an amount nor a default unit. In `跑步时长45分钟` the word `时长` still describes duration.

The host can match a measurement and a target in either order. For example, `My scale reads 4.5 kg. The cell only accepts grams.` needs a matching model candidate. The host extracts each field independently, checks literal spans, and checks the candidate against its own plan. A separate native tool call is still required. If the amount changes to `45`, the direction is reversed or the request is negated, no conversion is executed.

For `换算成公里每小时，晨跑时我每秒跑 3.6 米。` the target comes first. The host records `每秒跑 3.6 米` as the original source. A follow-up such as `改成米每秒，其他不变。` can change the target. After the user resolves an ambiguous gallon, `保持同一制式，换成 2.4 加仑。` keeps that choice. Canceling the request or switching to an incompatible unit prevents reuse.

An instrument reading and a temperature difference require different calculations. The host asks for clarification when the requested role conflicts with the reading or the direction of change. A form constraint such as `My timesheet asks for minutes. I worked 3.75 hours.` requires a matching candidate. Without one, the host asks the user for an explicit conversion request.

MCP discovery can suggest the pair before the host resolves the request. Always pass the complete user message to the host, including qualifiers and negations. Unknown clauses, ambiguous conventions and multiple amounts can require another turn.

### Reading compound measurements

The host and MCP discovery share rules for instrument names, Chinese speed units, and localized questions. For example, `每小时72公里换算成米/秒` and `每小时 72 公里等于每秒多少米？` both bind km/h to m/s. A separated target such as `每秒多少米` has a single span covering the phrase. For a Chinese length with an explicit integer and a final 半, such as `3 米半是多少厘米？`, the checked candidate value is `3.5`. The amount evidence covers `3 米半`. The same rule accepts a single Chinese digit from 一 to 九, including 两, in a complete length question such as `这根绳子有三米半，换成厘米是多少？`. Avoid calculating a value from a partial match such as `3 米半径`.

A discovery result that requests clarification has no execution authority. Check the capability ID, quantity kind and direction before using a suggestion. The query `¿Me pasas 2,5 litros a mililitros, por favor?` selects L → mL. An incomplete localized clause can request a new single measurement even when both units appear in the text.

## Integrate with an assistant

Route a standalone conversion turn to `request_conversion` on a trusted backend. Keep the original text from the user channel. The host resolves the input first. By default, it returns any clarification or refusal before inference. For eligible inputs, including identical units, it requests one native `convert_request({})` call. The model cannot provide a rewritten prompt, an amount, unit IDs, a selected convention, verification data or a result to this tool.

```python
from uuce_guard import request_conversion

def handle(user_text, chat):
    outcome = request_conversion(user_text, chat=chat, use_case="standalone_low_risk")
    # Only send this object to the user. Keep execution details in private audit logs.
    return outcome.final
```

The `chat(**kwargs)` callback must accept `tool_choice="required"` and `parallel_tool_calls=False` and return the native assistant message as a dictionary. In a general conversation with automatic tool choice, keep using `TOOL` and `resolve(original, message, use_case=...)` to validate an existing assistant message. Missing, malformed or multiple calls never authorize a conversion. Never stream model content or retry a missing call via the dedicated UI action.

### Independently checked model candidates

Use `CANDIDATE_SCHEMA` for a separate structured response. Pass the raw JSON string to retain duplicate-key detection, or a validated dictionary from a structured-output client. The candidate is separate from the one native, empty-argument `convert_request` action. Preserve the exact user message and the provider's native tool event. Do not reconstruct a tool call from JSON or prose.

```python
from uuce_guard import CANDIDATE_SCHEMA, check_candidate, resolve

text = "The label states 825 mm. Our form only accepts cm."
candidate_json = '{"action":"convert_request","reason":"none","value":"825","source":"mm","target":"cm","kind":"length","role":"scalar"}'
assert check_candidate(text, candidate_json).status == "READY"  # local check only

def handle_native_event(original, native_message, interpretation_json):
    out = resolve(original, native_message, candidate=interpretation_json,
                  use_case="standalone_low_risk")
    return out.final
```

Fields are strings. For conversion, use `convert_request`, reason `none`, the exact amount in ordinary decimal notation, canonical unit IDs without `cx:`, quantity kind and `scalar`, `point` or `interval`. The host independently checks the amount, direction, units, kind and role against the trusted user turn or the session's checked context and validates the plan locally. A two-clause interpretation may be accepted when a complete measurement clause and an explicit target clause agree. Unsupported text, ambiguous conventions and incompatible kinds remain blocked even when a model fills every field. A discrepancy on a clear input yields `CANDIDATE_MISMATCH` before authorization. The audit record contains the normalized, host-derived `execution.checked_candidate`.

`request_conversion` and `ConversionSession.turn` accept the same keyword. Omission retains the original deterministic path. If a response was required but missing, pass `candidate=None` to fail closed. Never omit it on a retry to rescue a failed candidate. The older `propose=` callback is a separate literal-quote protocol. Broader two-clause recognition applies only when that callback is absent.

Suppress interim model text as well as any reply to an intent acknowledgement. Render only `out.final` after the host returns. A model can repeat the input or calculate prematurely even when a valid native event was received.

### Field alignment for a model candidate

### Keeping a verified input across edits

With a model candidate, the host can verify an instruction to preserve the active input while changing one field. For example, after “Convert 3 hours to minutes” and “What if it were 4 hours?”, “保持这个时间，改成换算为秒” uses 4 hours. A repeated amount and source must match the active input. A previous amount cannot replace the current one. A qualified replacement object must have its own measurement.

“Keep that number but use imperial gallons as the source unit” explicitly reinterprets the numeric input in a compatible family. “Keep the volume” does not authorize that reinterpretation. “Keep the number and treat it as a temperature interval” requires a temperature context. A role change cannot also reverse the units. Supply the complete proposed fields and preserve the exact user turn for verification. Strict mode checks the edit and quotes separately.

The host can combine an activity, a place and a measured object in Chinese or English. It distinguishes an appliance display reading from a temperature difference and recognizes ingredient measurements in recipes. After “The timer ran for two hours. How many minutes is that?” a user can ask “What if it ran for three hours?” and then “What is the timer duration in seconds?” The second turn supplies the new amount. Only an unmodified pronoun with a compatible predicate can keep the earlier subject on this path. A failed turn clears the active conversion. Reset the session when changing users or tasks.

The quoted form accepts the exact fractional word in “a quarter” with or without the article. Returned offsets point to the chosen original quote. A temperature change verb such as “warmed by” must occur in the user's text and agree with the interval role.

A candidate can help resolve a measurement even when the host has no complete sentence pattern for it. The model proposes the conversion. The host independently finds one amount next to a source unit, checks the requested destination, and classifies the remaining words by physical property and role. For example, "I weighed out 300 grams of tea. How many kilograms is that?" can use the following candidate.

~~~json
{"action":"convert_request","reason":"none","value":"300","source":"g","target":"kg","kind":"mass","role":"scalar","edit":"request","quotes":{"value":"300","source":"grams","target":"kilograms","role":null}}
~~~

The additional checks cover English and Chinese descriptions of length, mass, duration, speed, volume, temperature, pressure and energy. They use a finite vocabulary. Missing evidence, an unrecognized word, a different object in the output question, or an unresolved unit convention can require clarification. The model cannot supply a missing number or select one of several meanings of a unit. A conditional follow-up may reuse a verified destination when the current amount and source are clear. The operation established by the host stays fixed during evidence checking.

For this path, the execution audit includes `execution.binding_method = "field_alignment"`. Continue to render only the verified response. Keep the original user turn intact, including when a model proposes a simpler wording. A missing or invalid candidate cannot grant permission to call the engine.

### Requiring evidence for each turn

For a stricter integration, use `GROUNDED_CANDIDATE_SCHEMA` as the separate structured response. Set `require_grounding=True` on `ConversionSession` at creation or on `check_candidate`, `resolve` or `request_conversion` for individual requests. This option rejects an omitted or seven-field candidate on a ready request. A supplied grounded candidate always has to pass every check.

```python
from uuce_guard import ConversionSession, GROUNDED_CANDIDATE_SCHEMA, check_candidate

session = ConversionSession(user_id="alice", session_id="thread-7", require_grounding=True)
candidate = dict(action="convert_request", reason="none", value="4", source="kg",
                 target="g", kind="mass", role="scalar", edit="request",
                 spans=dict(value=[0,1], source=[2,4], target=[8,9], role=None))
assert check_candidate("4 kg to g", candidate, require_grounding=True).status == "READY"
```

Pass the candidate to `session.turn` with the authenticated user message and the separate native call as usual. The host checks the entire message and computes the edit independently. Use `request` for a complete request, `value`, `target`, `convention` or `role` for one change, `reverse` for a swap, `identity` for matching the current source and `clarification` for a requested missing field. The host accepts a restricted set of these edits. It can compare a definite subject such as “the jug” to the original measurement when a model also corroborates the new value and unchanged unit.

Each span is a zero-based, half-open range of Unicode code points in the unmodified current user message. Include explicit repetitions. Use null for inherited or implicit fields. For a split speed quote the entire measurement as the source and its digits as the value. For temperature use the first supported marker of the chosen role. Full requests need explicit value, source and target spans. A follow-up `读数更新为12 公斤。` after the example uses `edit="value"`, value `"12"`, and spans `{"value":[5,7],"source":[8,10],"target":null,"role":null}`. The checked evidence is available in `execution.checked_candidate`. Check it separately from the per-field history of inherited facts.

When a model can quote text more reliably than it can count characters, use `QUOTED_CANDIDATE_SCHEMA` with the same grounding requirement. Replace `spans` with `quotes=dict(value="4", source="kg", target="g", role=None)` for the example above. The host locates each field independently and checks the literal text in the original message. Send exactly one evidence format. A wrong offset or an incomplete quote fails validation.

For written amounts, send the decimal value in the candidate and the original words as evidence. For example, `a quarter of a pound` uses value `"0.25"` and quotes `"a quarter"` and `"pound"`. In `三千米` the unit is `千米` and the amount is `三`. For a split reading such as `摄氏零下五度`, quote the entire reading for the source and `零下五` for the value. The numeric parser accepts standard Chinese integers through 9999 and decimals with digits after 点, English integers through 999 and common halves and quarters. It still requires an unambiguous unit, a compatible target and a definite temperature role.

For a duration such as `两分半`, the normalized value is `"2.5"` minutes. Quote `"两分半"` for the value and `"分"` for the source. These spans overlap. In `四分之一分钟` quote `"四分之一"` and `"分钟"` separately. The host also distinguishes an instrument from a unit in phrases such as “the energy meter recorded 310 watt-hours”.

For a temperature interval, the first explicit role noun remains valid evidence. A quote may also cite an earlier change verb from a phrase such as `rose by`. The host checks the complete verb. A change to a new reading, such as `rose to`, does not establish an interval.

### Object references in a conversation

Version 0.31.0 accepts more conditional readings with a named subject, a literal amount and an explicit source. For example, after “My rain barrel holds 8 US gallons. What is that in liters?” try “Suppose I used the smaller tub that holds 3 US gallons?” The second candidate needs value `"3"`, source `"gal_us"`, target `"L"`, kind `"volume"`, role `"scalar"` and edit `"value"`. For strict evidence use `dict(value="3", source="US gallons", target=None, role=None)`. The host checks the comparison against the previous amount, inherits the verified destination and requires fresh tool authorization. A trial with 10 US gallons contradicts “smaller” and must stop.

The parser supports a finite set of descriptions. When a request stops, ask for one complete measurement with a source and destination. Keep the original wording for evidence checks. An isolated matching quote cannot resolve an ambiguous gallon, an incompatible physical property or a negated request.

Use one authenticated session and a fresh candidate for each turn. For example, start with “My oak board measures two meters. What's its length in centimeters?” and try “What if I pick the pine board at three meters?” The user can then ask “Can I get that pine length in millimeters?” For this last turn, supply `edit="target"`, value `"3"`, source `"m"`, target `"mm"` and quotes `dict(value=None, source=None, target="millimeters", role=None)`. The reference must match the object in the current verified measurement. An older trial label cannot supply a new value. Inspect `execution.field_evidence` for the value and unit origins. Discarding the trial restores the original binding and its object references without extending the timeout.

### Reversible what-if questions

With an explicit candidate, the host can also recognize an unfamiliar object in a measurement such as “What if the amber spindle weighs 3 kilograms?” The object name is limited to a short noun phrase next to a supported predicate. It can identify the measured object in a subsequent question. It cannot supply a number, a unit or an operation. The host checks literals against the original message, including when it distinguishes weather or motion words from time and volume units.

For Chinese classifier references, the measured noun, classifier and dimension must agree with the active observation. A repeated number in a convention or temperature correction must match the last verified input. Ask for the complete measurement when the subject or the proposed change is unclear.

A device may use energy or run for a stated duration. The host checks the explicit unit pair together with the reported activity. A capacity question can place the requested output first. You can discard a hypothetical measurement to restore the previous one. When a user refers to the last amount, carry only the active verified input into a change of convention or temperature role.

State both the source convention and the destination when changing the regional meaning of a quantity. For example, after `7 US gallons to liters`, `Use 7 imperial gallons instead, still in liters` changes the input convention. `What is that in imperial gallons?` instead asks for a new destination. If the user also states a new temperature role, the two temperature units and value must agree with the verified measurement. In an explicit capacitance request, `F` can denote farads. A bare `F` cannot establish that quantity.

Quote the full spoken decimal, including zeros. For `Convert two point zero five kilograms to grams`, use the value `2.05` with the literal `two point zero five`. Up to twelve individual digit words may follow `point`. The same literal logic applies to verified follow-ups. A location or a classifier can distinguish the active object, and an earlier width cannot establish a new height.

A conditional question can name an item by its size. After `Convert 2 kilograms to grams`, the follow-up `What if I buy the 4-kilogram bag instead?` uses `4` and `kilogram` as distinct quotations. Keep the hyphen outside both quotes. Negative amounts, bounds, and mismatched measurement axes do not license this edit. A repeated output label must agree with the requested unit.

For a known catalog entry, keep the exact case and the `cx:` prefix in the user's source and destination. For example, `Convert 1 cx:uP to cx:Pa_s` names two explicit units. The model candidate supplies `uP` and `Pa_s` as IDs and `cx:uP` and `cx:Pa_s` as quotes. An upper bound such as `up to 1` still needs clarification. A catalog hit alone does not establish a conversion. Source and target must have compatible kinds and a verified, supported meaning.

In a follow-up, retain the measured axis, the relevant object or instrument, and the active input. A new target such as a different gallon convention is distinct from reinterpreting the original gallon amount. Explicit changes of direction must include both units when a different input is supplied.

A follow-up can place the subject before the condition. After a verified length conversion, `What about the patio door rod if it's five meters long?` supplies the new input. `What's the patio door rod length in millimeters?` uses that input. When the subject is an instrument, a follow-up can name the monitored object and its reading. A qualifier such as `rear` in `rear tyre` must remain attached to that object.

For environmental temperature readings in Chinese, quote the location with its predicate, for example `房间里现在是` from `房间里现在是二十摄氏度`. A time word or a verb on its own cannot establish the role.

A conditional measurement can identify an object by its location. After `Convert 2 meters to centimeters` and `What if the rail for the side window measures four meters?`, the session can verify `Give me the side window rail length in millimeters.` A different window or a change from length to width needs fresh evidence. The amount stays linked to the verified turn that supplied it. A requested output unit uses the `target` edit, even for a regional output. The `convention` edit changes the input convention while preserving the number. A temperature reading and a temperature difference require distinct evidence.

The session can match a new measurement to an explicit predicate and the verified unit pair. After `Convert 2 hours to minutes`, a user can ask `How about the evening rehearsal lasting three hours?` and then `Give the evening rehearsal duration in seconds.` The second turn supplies the amount and source while the last turn supplies the destination. The host checks the active subject, time qualifier and property before carrying a value forward.

For grounded edits use `convention` only when switching the source within a recognized family. Changing the destination, including a switch from imperial to US gallons as output units, uses `target`. Keep `reverse` for an explicit reversal of both sides. For a thermometer reading the quoted role can be the complete display cue directly attached to the value, such as `温度计显示`.

The host and discovery adapters recognize compound quantity names in both directions. For example, `How many watt-hours are in an energy consumption of 2 kilowatt-hours?` identifies energy. A power label with the same units requires clarification. Context also distinguishes a container such as `my garden barrel` from a quantity in barrels.

With a matching model candidate, a verified session can interpret a reciprocal question with both units and a new input. A change of temperature role or unit convention that repeats the number must match the latest verified input. For example, after converting 6 US gallons to liters, `What if those 6 gallons are imperial gallons instead?` can reuse the destination. In quoted mode the source evidence is `imperial gallons` and the inherited target has no quote.

A conditional question can name a measured subject before or after the quantity. For example, after a verified delay in seconds converted to milliseconds, “And for a delay of 9 seconds?” reuses the same direction. A follow-up can change the destination while retaining that input. A convention change requires an explicit numeric reference. If the user repeats the destination or supplies temperature labels, they must agree with the verified direction and requested role.

In a verified conversation, a literal reciprocal question such as “How many kilowatt-hours is 300 watt-hours?” after kWh to Wh is a `reverse` edit. In a fresh session the same self-contained question is a `request`. A failed turn cannot establish the direction for the next edit. Quoted numerals must retain their full magnitude, including the article in “a hundred”.

For a correction to a named measurement, repeat the subject and input unit. For instance, after a verified pressure measurement from a gauge, a revised gauge reading can replace the amount. A change from a gauge to a sensor requires a fresh measurement. A request to keep the input and express the volume in milliliters may change only the output unit of a volume measurement. A temperature reading and a temperature difference require separate roles.

Host 0.55.5 can evaluate a conditional question after a verified conversion. For example, after `4 kg to g` the user may ask `What if it were 6 kg instead?` or `如果重量改成 6 公斤呢？`. Pass the authenticated message, its own model candidate, and a fresh native call to the same session. The new conditional parser requires a single amount and an explicit source unit. The candidate must describe the whole proposed conversion, including any inherited destination. A quantity change uses `edit="value"`. The independent checks still apply to a convention, temperature role or direction change. A bare number, an unresolved convention or a conflicting subject cannot supply missing evidence.

Display a verified trial as a hypothetical result when `out.execution["context"].get("hypothetical")` is true. Follow-up edits use the last verified trial. The session retains one copy of the verified fields from before the first trial. To discard the whole trial from an authenticated application control, call

```python
restored = session.discard_scenario(user_id="alice", session_id="thread-7")
```

This returns a boolean without calling a model or calculation service. It restores the original fields with their provenance and the original expiry. A new request, reset, failed verification or expiry clears the trial history. Keep this method private to the application. Always require new authorization for the next calculation.

An authenticated temperature reading may supply the scale for a follow-up such as `那读数是24度呢？`. Quote only `24` and `读数` in that turn. A new conditional temperature difference that explicitly restates both units and a different magnitude uses `edit="request"`. The host verifies every field again and retains the original trial expiry and rollback state. A change of gallon convention must name the new system and keep the amount and target unchanged.

### Continuing an explicit measurement

Keep the user's full text in the authenticated session. For example, after “The pitcher holds 4 US gallons. How many liters is that?” the question “What if it held 2 US gallons?” can reuse the destination. A bare unit pair in the first message does not establish what “it holds” refers to. A reading can similarly refer to an instrument, and an explicit temperature change keeps the interval role. When the requested property conflicts with the units, ask the user to resolve it.

For a follow-up such as “那 30 克换成公斤是多少？” after “4 kg to g”, supply the entire new proposal. In strict mode the edit is `reverse` and the offsets quote the new value and both units. In a fresh session the same complete question is a `request`. A follow-up with no target cannot inherit a destination from an expired session. Conditional edits require a verified predecessor and each turn needs its own authorization. Keep the same session for the trial so that discarding it restores the pre-trial values.

### Choosing an item or a unit convention

For an alternate item, repeat the item name and give one measurement in the current source unit. For example, after “I have a jug marked 3 US gallons. What's its capacity in liters?” a user can ask “What if I use the smaller jug marked 2 US gallons?” The host checks the noun, the input unit and whether the new amount is smaller. An explicit follow-up about the smaller jug can refer to the latest verified selection. Discarding the trial removes that selection. Changing a duration **to** a shorter value is supported. Subtracting a duration requires a separate computation.

When a new regional unit could apply to either side, the host can return `UNIT_PAIR` with a question asking which side to change. Display the question from `out.final`. For example, after converting imperial gallons to liters, “Use US gallons this time” could change the input convention or request a new output unit. The user can clarify with “Use US gallons as the input” or “Use US gallons as the output”. A reply must repeat the specific unit and its purpose. A model proposal or an isolated “yes” cannot answer for the user.

With strict evidence enabled, mark a change to the source convention as `edit="convention"` and a change to the output as `edit="target"`. Quote the unit in the clarification turn. Inherited fields have null spans. Send that turn with its own native call, in the same authenticated session and within the original lifetime.

### Measurement context

The host and MCP search share a bounded set of source and target clauses.
For example, “瓶子上标着35毫升，我想知道相当于多少升。” binds 35 mL → L.
A search hit is only a suggestion. Keep the original message for host authorization.
A form constraint alone cannot authorize conversion. Broader interpretations can still
require a separate structured candidate. For example, “The label states 825 mm. Our form only accepts cm.”
requires a matching candidate and a separate native call.

Mass ↔ volume and power ↔ energy retain the `DIFFERENT_KINDS` refusal code. The explanation identifies the need for density or duration.
Use a separate physical model. A recognized pair without a permitted route stops with
`OUTSIDE_COVERAGE`, including unsupported same-unit requests. No result may be inferred.

### Expected behavior

| User request | Delivered output |
| --- | --- |
| 825 mm to cm | With a valid native call and verified result, COMPLETE with value 165/2 and unit cx:cm |
| In meters, how much is 2.75km? | Bind km as source and m as target |
| 我想知道2.75千米折合多少米。 | Bind km as source and m as target |
| 1 N*m to J | CLARIFY whether the product represents work or torque |
| 功 1 N·m 等于多少焦耳？ | Normalize work to J, verify the J → J request, then return 1 J |
| 扭矩 1 N·m 等于多少焦耳？ | REFUSE |
| 3 gallons to liters | CLARIFY, with explicit US and imperial options, before any SDK call |
| 3 US liquid gallons to liters | Eligible as a fresh user request |
| 4.25 斤转为克 | CLARIFY, listing possible regional definitions |
| 17 °C to °F | CLARIFY, asking whether this is a reading or a temperature difference |
| 2 kg to meters | REFUSE, with no conversion value |
| 压力2 kg 转 g | CLARIFY because pressure and mass disagree |
| 2 kg 转 g 单位不变 | CLARIFY because changing the unit contradicts the request |
| 60 rpm to rad/s | COMPLETE with value 2π and unit cx:rad_s |
| 1 rad/s to rpm | COMPLETE with value 30/π and unit cx:rpm |
| Missing tool call or expired verification | No numeric result is released |

## Languages and input limits

English and Chinese support direct requests and contextual measurements. In the default path the host can recognize neutral greetings, report context and thanks around a complete request. It still passes the unedited turn to the authorization callback. Negation, conflicting quantities, missing conventions, multiple amounts and unsupported clauses cannot grant permission.

The [shared grammar](uuce_guard/localized.json) also recognizes direct, single-turn conversions in Spanish, French, German, Portuguese and Japanese. It covers length (km, m, cm, mm), mass (kg, g, mg), volume (L, mL) and time (h, min, s). Both the language and the unit word must match a reviewed form. Symbols are case-sensitive. A successful match enters the same host and SDK checks as an English or Chinese request.

| Example | Bound input |
| --- | --- |
| ¿Cuántos milímetros hay en 3,25 centímetros? | 3.25 cm → mm |
| Convertissez 8 kilogrammes en grammes. | 8 kg → g |
| Rechne 15 Minuten in Sekunden um. | 15 min → s |
| Converta 2,4 quilômetros para metros. | 2.4 km → m |
| ７５分は何秒ですか？ | 75 min → s |

The four European grammars accept an unambiguous decimal point or comma. Japanese supports half-width and full-width decimal points and digits. Grouped digits are unsupported. For ambiguous forms such as 1,234 or 1.234, ask for an ungrouped integer or an explicit decimal such as 1.2340. Other languages and broader localized search results do not expand this authorization scope. System questions and follow-up phrases still use English and Chinese. Use the returned reason code for localized UI messages.

## Follow-up turns

Keep one in-memory `ConversionSession` per authenticated user and conversation.
Construct the owner IDs and user message from trusted application events. Never
let a model set the role, owner, session ID, TTL or use case. Reset the session on
logout and task switches. Discard expired instances from your application cache.
The lifetime defaults to 300 seconds. The original deadline also applies to
clarifications and amount changes. Calls on the same session are serialized.

```python
from uuce_guard import ConversionSession

def start(user_id, session_id):
    return ConversionSession(user_id=user_id, session_id=session_id, ttl_seconds=300)

def on_user_turn(session, user_id, session_id, text, chat):
    out = session.turn({"role": "user", "content": text}, user_id=user_id,
                       session_id=session_id, chat=chat, use_case="standalone_low_risk")
    return out.final
```

For example, on the same session send “3 加仑等于多少升？”, then “美制液体加仑。”
and finally “那 5 加仑呢？”. The first message asks for the convention. After
successful verification of the second turn, the third reuses the confirmed
US liquid gallon and litre target. It requires a fresh native call and a new
SDK check. “What about 5 gallons?” and “那 5 呢？” use the same rule. Conflicting
units, expired context or failed execution require a fresh request. A complete
new request is interpreted independently. A work product cannot serve as a torque alias. An explicit
reference to the same work record can request another energy output.
Only return `out.final`. The private `execution.context` may
contain original user text, the explicit reply and the current turn.

The session accepts a bounded set of explicit changes. A request such as
`Convert 2 kg` can be completed with `in grams please`. After verification,
`Correction, 8 kg` reuses the target. `Reverse the direction for 935 grams`
uses the previous target as the new source, with a fresh amount. A requested
change to the target uses the last verified original amount, never the
computed answer. Prior state is consumed on the next turn. A failed
authorization, candidate mismatch, invalid edit or expired context cannot
seed another change. A recognized new clarification can open its own pending
state. A model cannot supply the user's answer to that clarification.

For example, `6 米换成厘米` → `目标改成毫米` → `不是，改成 7 米` → `改回厘米` ends with 700 cm. A value correction that supplies a unit must match the verified source. An explicit target change still needs its own authorization and verification. After an invalid edit, ask for a complete new measurement.

### Field-level clarification and audit

The first request establishes one measurement with five slots. The host keeps an immutable value and a source turn for each resolved slot. A recognized clarification fills a gap. A correction may write only the fields allowed for that operation. The session never constructs another sentence from the original request. It parses a self-contained new task separately and starts a new chain at turn 1.

For example, one application session can handle the following sequence.

| Turn | User message | Host behavior |
| --- | --- | --- |
| 1 | `Convert 2 gallons` | Ask which gallon. `missing_fields` is `("source", "target")`. |
| 2 | `US` | Record `cx:gal_us`. Ask for the target only. |
| 3 | `liters` | Check the complete inputs, request authorization and verify the result. |
| 4 | `What about 4 gallons?` | Change only the amount. Request new authorization and verify again. |

Read `out.code` and `out.missing_fields` together. An empty tuple on an unsupported request means there is no resumable field question. If both units are explicit and only the amount is missing, a single unsigned decimal suffices. For a missing source, `Convert 6 to liters` can be followed by `gallons` and `US`. For a temperature, `Convert 5 °C` can be followed by `in °F` and `a reading`. An explicit correction such as `I meant a temperature difference, same value` changes only the role. Two ambiguous units still require a fresh, explicit request.

After an execution attempt, inspect `out.execution["field_evidence"]` privately. Its keys are `value`, `source`, `target`, `kind` and `role`. Each record gives the normalized `value`, chain-relative `turn`, `method` and authenticated `user_text`. A `basis` can supply the earlier unit family or the provenance of a swapped unit. In the four-turn example, the amount comes from turn 4, the source from turn 2 with its basis in turn 1, and the target from turn 3. Only the latest evidence per field and bounded supporting references are retained. These are application records containing user text. They are neither SDK attestations of intent nor model inputs.

A model candidate can corroborate complete fields. It cannot fill an empty slot, select a default or grant authorization. Each completed edit is checked against the local SDK plan before a separate native call. Return only `out.final`. Reset the session whenever the application knows the topic has changed.

### Literal field evidence

A trusted application can audit the words that supplied a number or a unit. For single-turn requests, `out.execution["input_spans"]` maps each unambiguous literal to a pair of zero-based Python string offsets. The start is inclusive and the end is exclusive. Use the exact original message, including whitespace. Localized numbers keep their original punctuation and digits in the evidence.

```python
if out.execution:
    for name, (start, end) in out.execution.get("input_spans", {}).items():
        original_fragment = original_text[start:end]  # private audit data
```

For a session, consult `out.execution["field_evidence"]`. A record can contain a `span` with `start`, `end` and `text`, indexed into that record's `user_text`. A field inherited from another turn keeps its earlier reference. The unit word that prompted a convention question may be in `basis.span`. Derived fields, implicit references and ambiguous alignments can lack a literal span. The application must never supply offsets or infer authorization from a span. Keep this audit data private.

The host distinguishes instrument nouns from length units and English contractions from symbols. A complete request can combine a measured input with an explicit output clause. The same output wording can fill a missing target or change one after verification. The host accepts only reviewed, complete clauses and checks the measurement type. For example, `The meter displays 43.8 kPa. Could you give us the equivalent in Pa?` binds the two pressure units. A request to convert hours can end with `I haven't chosen the output unit yet.` and continue with `Report it in minutes, please.`. A separate unsupported instruction can prevent binding even when a model predicts the correct fields.

## Optional model extraction

Pass `propose=chat` to `request_conversion` or `session.turn` to opt in. Leave
it unset to avoid sending unresolved text to a model. The callback uses the
same native tool interface as `chat`. A simple or ambiguous request such as
“3 gallons to L” never needs the extraction callback. The host considers it only for requests with two unambiguous units and a single
amount. The optional callback retains the extra quote check on previously
unresolved framed sentences, even when the default path can now parse the
whole message. Its schema restricts the quantity kind and role. The host also
skips proposals when a bounded scan establishes that no allowed substring
would bind. A failed proposal never falls back to direct execution.

```python
out = request_conversion(
    "For my spreadsheet, could you please check 825 mm to cm? Thanks!",
    chat=chat, propose=chat, use_case="standalone_low_risk",
)
```

For that example, the only permitted extraction tool is `propose_conversion`.
Its arguments must contain the literal quote `825 mm to cm`, value `825`,
from `mm`, to `cm`, quantity_kind `length` and role `scalar` as strings.
The host admits only a limited set of greetings, reporting context and polite
phrases outside the quote. It independently binds the quote and compares
all five fields, including the actual unit spellings and direction. It will
ask for a restatement when the evidence cannot be verified. Even a valid
proposal needs a separate zero-argument `convert_request` call against the
original user message. The extraction tool cannot authorize execution, set
a convention, override a previous refusal or supply a numeric answer.

### Resolve a clarification without a session

The standalone `clarify_request` helper still serializes a fully resolved request for legacy callers and checks the text round trip. Use `ConversionSession` for field-level continuity and more than one clarification.

Save the pending request in the trusted application, scoped to the same user and conversation. Accept a new user message or explicit UI selection. Discard stale questions when the user changes tasks. Never pass a model-generated answer as the user choice.

```python
from uuce_guard import clarify_request, request_conversion

def continue_turn(saved_text, user_reply, chat):
    try:
        bound = clarify_request(saved_text, user_reply)
    except ValueError:
        return {"decision": "CLARIFY", "question": "Please restate the complete conversion."}
    outcome = request_conversion(bound, chat=chat, use_case="standalone_low_risk")
    return outcome.final
```

For example, use "US survey" for "2 ft to m", "台湾" for "2 斤转克", and "温差" or "读数" for "20 °C 转 °F". An ambiguous answer, multiple unresolved conventions, or a Boolean confirmation cannot authorize execution. Store the original, explicit reply, resolved request and outcome.execution together in a private audit record if needed. For explicit form submission see [clarification_example.py](clarification_example.py).

The stable ID `cx:N_m` denotes torque. For declared work, the host records the local SI identity `N·m = J` in `execution.host_normalization`. The SDK verifies the canonical ID pair only. If the target is the work product, `final.unit` stays `cx:J` and `final.display_expression` is `N·m`. No receipt for a torque conversion or arbitrary formula is implied.

## Corrections and search updates

For a verified request such as `Convert 2.35 hours to minutes.`, a subsequent `Keep the input, but give me seconds.` changes the target. A third message such as `Actually, make that 1.25 hours, same output unit.` keeps hours and seconds and produces 4500 seconds. The evidence records the source from turn 1, the target from turn 2 and the amount from turn 3. A source mismatch, an expired conversation or an invalid clarification prevents reuse.

When upgrading from the old local stdio adapter, restart the CalculatorX connection once. The site adapter checks its search dependencies between requests and reloads the handler when a dependency changes. Changes to the adapter itself need a restart. The public Worker picks up code changes through its normal deployment.

## Measurements in context

The host binds a single decimal magnitude to the unit next to it. A measurement verb or label can imply a quantity. An explicit target cue establishes direction, even when the target comes first. The host keeps the original input for authorization. For example, “The hike lasted 2.4 hours. How many minutes is that?” binds hours to minutes. Replacing hours and minutes with kilograms and grams conflicts with “lasted” and requires clarification.

[Reviewed expressions](../../uuce_agent/phrases.json) and [measurement cues](uuce_guard/semantics.json) are shared with MCP discovery. In MCP responses, check `structuredContent.results[0].unit_candidates` or the top-level `structuredContent.unit_candidates` when there is no hit. For `needs_context`, ask the user for the missing field. For `blocked`, stop. Never infer permission to calculate from a search result, hit count or absence of a warning. Recheck the original message in the trusted host.

## Scope

The parser accepts a controlled set of direct expressions and contextual measurement requests, one decimal magnitude (including a one- or two-digit exponent) and known unit spellings. For example, use `3 m/s to km/h`, `temperature reading: 5 °C to °F` or `温差 2 kK 转为 °C`. Compound formulas, ranges, multiple amounts, arbitrary prose and unknown definitions are outside this interface. After expansion the magnitude is limited to 1,000,000 and 12 fractional digits.

Short direct requests such as `2.5Å转成m` or `convert 2 cx:qm to cx:m` can draw on the [full directory](../../uuce_agent/vocabulary.json). The SDK exposes all 33,682 IDs via `lookup_unit`. The host still checks the user's original spans, ambiguity, current usage and route. Ask for a confirmed ID when a name has multiple interpretations. Use structured fields for activity or arbitrary-unit references. The 19 lookup-only entries have no production reference route.
Negative inputs require distinct Celsius, Fahrenheit or kelvin units and a point or interval role.
Points below absolute zero are refused. The production receipt covers reference checks only.
For mass and volume or power and energy, `NEEDS_CONTEXT` identifies the missing density or duration.
A request restricted to unit scaling is refused when it would require a physical model. Case matters for symbols. Clarify unsupported or ambiguous wording with the user. The grammar cannot establish the intent behind arbitrary natural language.

An approved native call invokes the existing SDK and its production checks. The host validates the input echo, capability, version, attestation shape and expiry. It recomputes the exact coefficient, powers of π, decimal34 and binary64 from a bundled table for the supported vocabulary. This checks arithmetic against the same released definitions. It does not independently establish that the definitions are correct.

The final value is text. It can be a fraction or a symbolic expression such as 2π, π/30 or 30/π. Keep final.unit with it. For machine use read execution.result.exact (numerator, denominator, pi_power). The full SDK approval is retained in execution.result.preflight. On derived routes its verification_scope is reference_legs_only. The receipt covers the listed steps. The host checks those steps and the local result separately. For failed executions use final.decision and execution.result.decision. A successful preflight alone never permits output. There is no model arithmetic fallback. Applications may display the numerator and denominator as an exact decimal when that representation terminates. Never reuse a result for a different input or a later turn. Do not use this integration for high-risk decisions.

## Explicit converter action

When a user submits a dedicated conversion form, the application can call the SDK through the same checks without an inference step. Keep this action private to the trusted application. Do not register it as a model tool.

```python
from uuce_guard import submit_conversion
outcome = submit_conversion(user_text, use_case="standalone_low_risk")
print(outcome.final)
```

The original [explicit_mode.py](explicit_mode.py) adapter is included in the source ZIP for applications with an explicit conversion form. Version 0.55.5 includes the required native-call workflow in the wheel as `request_conversion`.
