# NOMO AUTO — Account safety & platform compliance

> **Honest note:** no software can guarantee that a platform will never limit or ban an account. Platforms decide this themselves and change rules often. NOMO AUTO is built to keep you *well inside* the rules; you remain responsible for how you use it. Always check the current official terms linked below.

## 1. What NOMO AUTO does for you automatically

| Protection | Default | Why |
|---|---|---|
| Wait before every automatic reply (comments, DMs, chat) | 30 s (choose 5 / 30 / 60) ±30 % random | Replies look human, never instant |
| Spacing between sends on one platform | ≥ 80 % of the wait, never under 10 s | No back-to-back bursts |
| Hourly cap per platform | 30 (15 / 30 / 60) | Stays far below API limits |
| Daily cap per platform | 100 (60 / 100 / 200) | Avoids spam-pattern detection |
| Per-person cap | 3 replies / 24 h | Stops loops and pestering |
| 24-hour messaging window (Instagram, Messenger, WhatsApp DMs) | enforced | Meta only allows replies inside the window |
| Comment age limit | 7 days | Old threads are not revived automatically |
| Opt-out | STOP / UNSUBSCRIBE honoured forever | Consent |
| Sensitive words (refund, payment, complaint, legal, fraud…) | always sent to a human | Safety & liability |
| Rate-limit / spam warning from a platform | that platform auto-pauses 6 h | Protects the account |
| Posts | max 10 / platform / day, 5 min apart | No flooding |
| Reply variants (`text A \|\| text B`) | supported | Avoids identical repeated text |
| “Automated reply” label on AI replies | on | Transparency |
| Quiet hours, **Pause all automation** | optional | Full control |
| Data retention | 90 days | Data minimisation |
| Connect confirmation (“I own / am authorised…”) | required | Authorisation |

## 2. What you must do

1. Connect **only accounts you own or are authorised to manage**, using the platform's **official API credentials** — never share passwords with NOMO AUTO.
2. Message **only people who contacted you first or opted in**. Do not send unsolicited or bulk DMs, do not scrape followers, do not buy followers/likes.
3. Do not post misleading, hateful, illegal or copyrighted content. Do not impersonate others.
4. Keep rules *specific* (keywords, one post) instead of replying to everything.
5. Start slowly with a new or recently created account (warm-up): use the 15 / hour option for the first week.
6. If a platform warns you, press **Pause all automation**, read the warning, and do not resume until you understand it.
7. Publish a **Privacy Policy** and **Terms** if you run a Meta/Google/LinkedIn app for others (templates in `docs/`), and provide a data-deletion route (`/api/data-deletion` for Meta).
8. Respect local laws: GDPR/UK-GDPR, India's DPDP Act 2023, CAN-SPAM/TCPA where relevant. Tell people when they talk to automation.

## 3. Platform rules to follow (verify current versions)

| Platform | Key rules that matter for automation | Official documents |
|---|---|---|
| **Instagram / Facebook / Messenger** (Meta) | Use Graph API with a Business/Creator account; DMs only within 24 h of the user's last message (human-agent tag up to 7 days); private replies to a comment only within 7 days, once per comment; no spam, no unsolicited promotion; app review for production permissions; honour deletion requests | developers.facebook.com/terms · developers.facebook.com/devpolicy · developers.facebook.com/docs/messenger-platform/policy |
| **WhatsApp Business** | Opt-in required; free-form replies only inside the 24 h customer-service window, otherwise approved templates; no spam; respect quality rating & messaging limits | whatsapp.com/legal/business-policy · developers.facebook.com/docs/whatsapp |
| **YouTube** | YouTube API Services Terms & Developer Policies; no artificial engagement, no repetitive spam comments; quota limits; replies/uploads need OAuth consent | developers.google.com/youtube/terms/api-services-terms-of-service · developers.google.com/youtube/terms/developer-policies |
| **LinkedIn** | API Terms of Use; messaging API only for approved partners; no scraping or automation of member accounts; post only via official endpoints | linkedin.com/legal/l/api-terms-of-use · linkedin.com/help/linkedin/answer/a1341387 |
| **X (Twitter)** | Developer Agreement & Policy; no spammy/duplicate or bulk automated replies; label automated accounts; respect rate limits | developer.x.com/en/developer-terms/agreement-and-policy · help.x.com/en/rules-and-policies/x-automation |
| **TikTok** | Developer Terms; official Login Kit scopes only; no automated engagement or scraping | developers.tiktok.com/doc/overview |
| **Pinterest** | Developer Guidelines; no spam or deceptive automation | developers.pinterest.com/terms |
| **Telegram** | Bot ToS: do not spam; stay under ~1 message / second per chat and ~30 / second overall (20 / minute in groups) | core.telegram.org/bots/faq · telegram.org/tos/bot-developers |

## 4. If an account is restricted
Stop automation, do not create duplicate accounts to bypass it, appeal through the platform's official support, and remove whatever triggered it (identical messages, too many replies, unsolicited DMs).

*This document is general guidance, not legal advice.*
