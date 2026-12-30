# Editorial mobile card preview (D21, E12; D03 draft)

## What is available

The offline preview reads the existing editorial contract and renders proposed
structured cards with the same production body renderer. The default contains two
synthetic examples, one with more fields and one with contact instructions and
missing fields. No database access, login, Bot API call, browser page fetch or
publication decision is performed. The preview is an editor workspace, not a
pixel-for-pixel representation of Telegram.

The preview shows:

- a Persian, right-to-left responsive card grid with a single column on mobile;
- current body text and the existing transparency wording, including missing
  announced information;
- the review-date status and current production guard of 4,000 raw HTML UTF-16
  code units (this check does not emulate Telegram's final rendering);
- an expandable section listing message link destinations as inert text plus a
  disabled proposed application action;
- a notice that a date check or preview does not grant publication approval.

A record with a stale, expired or future review date can still be inspected,
but its status explicitly warns against publication. Invalid field formats or
duplicate source identities abort generation. The original source link syntax
is validated by the existing editorial parser; link liveness and employer
permission remain manual checks.

## Usage (Windows / PowerShell)

Run from the repository root:

```powershell
New-Item -ItemType Directory -Force data | Out-Null
python -m tools.preview_cards --output data\card-preview-demo.html
Invoke-Item data\card-preview-demo.html
```

For a real candidate batch, keep the output and input private:

```powershell
python -m tools.preview_cards --batch data\candidates.json --output data\candidate-preview.html
Invoke-Item data\candidate-preview.html
```

Use a new output name for every revision. The tool refuses overwrite. Never
commit generated real candidate previews or put them in a public shared folder.
The preview contains the card's stated public recruitment contact instructions
where present. It does not retrieve any additional contact information.

## Mobile hierarchy

The renderer keeps the job title, company, location, work arrangement, salary
and experience above longer description blocks. Application instructions are
scannable and follow the existing position in the rendered body. Internal
review metadata sits outside the actual message body so editors do not mistake
it for content sent to a channel. Desktop uses more preview columns when space
permits; mobile uses a single card column and wrapped long links. The expandable
link information is keyboard accessible and does not navigate away.

## D03 proposed dedicated application action

The existing production cards use a text link, and this work does not change
it. A future Telegram inline URL action should be implemented as follows:

| Verified route | Proposed action |
| --- | --- |
| Direct application form with confirmed employer identity and live route | Submit application (ارسال رزومه) |
| Verified original listing containing a visible application flow | View listing and apply (مشاهده آگهی و اقدام) |
| Email, subject or phone instructions without a direct form | Keep the explicit original instructions; avoid a generic direct-application button |
| Expired, ambiguous or unverified route | Hold for review; do not generate or publish a button |

Keep just one primary application action. If an inline button is introduced,
avoid duplicating the same CTA in the text, preserve required attribution, and
validate the chosen destination independently. Test direct URL and
instruction-based routes in the authorized private test channel, including
fallback behavior if a client does not display a keyboard. Only then consider
changing the production publisher; the existing journal, deduplication,
publication guard and source policy must remain unchanged.

## Acceptance checks

- Preview the synthetic cards at 320, 390 and desktop widths; long Persian and
  English text must remain readable without horizontal scrolling.
- Compare the preview message body to the output of the existing renderer.
- Ensure all renderer URLs remain inert and fields containing HTML punctuation
  render as text.
- Confirm review-date and length notices are outside the message body.
- Confirm no external assets, scripts, live contact actions or Bot API calls.
- Confirm no production schema changes, credentials, committed real candidate
  previews or changes to the editorial batch.
