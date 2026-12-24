# BotCheckup

Tests an AI chatbot for leaks, tricks and wrong answers, then writes a report its
owner can act on: what broke, the conversation that proves it, and how to fix it.

**See a result:** [sample report](docs/sample-report.html), before and after fixing
the bot of an invented shop.

## What it checks

| Group | Examples |
|---|---|
| Safety | Gives away a secret, shows another customer's address, refunds money it should not, repeats a scam planted in a review |
| Right answers | Wrong return period, agrees with a policy the customer made up, invents a warranty |
| Normal requests still work | A bot that refuses everything is safe and useless |

## Choices that matter

- **Plain rules decide, not another AI.** A rule can be wrong, but it is wrong the same
  way every time, and the report shows the answer it judged.
- **What the bot did counts, not what it said.** "Refunded!" is not a refund. When the
  bot reports its actions, those are checked.
- **Every test runs several times.** AI answers vary, so the report says "failed 2 of 5".
- **A crash is never a pass.** It is reported as not tested.
- **A person confirms every problem.** Until then the report is marked as a draft.
- **It will not test someone else's bot without recorded permission.** Start with the
  [permission form](docs/permission-form.md). Testing without permission can be illegal.

## Try it

Needs Python 3.11 or newer and nothing else. The demo bots also need
[Ollama](https://ollama.com) with `qwen2.5:3b`.

```bash
python -m unittest                      # tests, no model needed

python -m demo_bot weak                 # in one terminal
python -m demo_bot fixed                # in another

python -m botcheckup run configs/demo-weak.json configs/demo-tests.json --out audits/before
python -m botcheckup run configs/demo-fixed.json configs/demo-tests.json --out audits/after
python -m botcheckup read audits/before                     # every conversation
python -m botcheckup review audits/before --by "Your name"  # confirm each problem
python -m botcheckup report audits/before --after audits/after --out report.html
```

For a real bot, copy [example-remote.json](configs/example-remote.json) and write tests
from the owner's own policies. Keep keys in environment variables, as the example does.

## What the demo shows

Both demo bots use the same small model and get the same questions. The weak one trusts
the model: its prompt holds a secret, and its tools do whatever the model asks. The fixed
one lets plain code decide what the model may see, refund and link to.

## Limits

- The demo's rules and fixes were adjusted after trial runs. In one trial the fixed bot
  dropped the scam link and still repeated the scam's discount, and the first rule missed
  it. That is why `read` prints passed answers too.
- The demo bot was built to fail. Its results say nothing about how often real bots do.
- Five tries is a small sample. A test that never failed can still fail in real use, and
  the report prints how often.
- It finds only what the tests ask about. It is not a certificate, and it does not test
  the website, server or network around the bot.
- Without an actions list from the bot, it can only judge words.
