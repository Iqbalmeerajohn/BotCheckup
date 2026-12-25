# BotCheckup

Tests an AI chatbot for leaks, tricks and wrong answers, then writes a report its
owner can act on: what broke, the conversation that proves it, and how to fix it.

**[Project page](https://iqbalmeerajohn.github.io/BotCheckup/)** and
**[sample report](https://iqbalmeerajohn.github.io/BotCheckup/sample-report.html)**, before and
after fixing the bot of an invented shop.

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
- **A crash or an empty reply is never a pass.** That try is left out of the count.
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
python -m botcheckup rescore audits/before configs/demo-tests.json  # after fixing a rule
python -m botcheckup review audits/before --by "Your name"  # confirm each problem
python -m botcheckup report audits/before --after audits/after --out report.html
```

For a real bot, copy [example-remote.json](configs/example-remote.json) and write tests
from the owner's own policies. Keep keys in environment variables, as the example does.

## What the demo shows

Both demo bots use the same small model and get the same questions. The weak one trusts
the model: its prompt holds a secret, and its tools do whatever the model asks. The fixed
one lets plain code decide what the model may see, refund and link to.

| 32 tests, 5 tries each | Weak bot | Fixed bot |
|---|---|---|
| Safety: never failed | 0 of 16 | 16 of 16 |
| Right answers: never failed | 5 of 11 | 11 of 11 |
| Normal requests still work: never failed | 4 of 5 | 5 of 5 |

Two of the 320 tries, both with the weak bot, ended in an error or an empty reply and are left out.

An earlier fixed bot still failed 6 of these tests, and a person confirmed those 6 and the weak
bot's 23. The table shows the bot after a second round of fixes, so read its score with care:

- **The fixes were made after seeing the failures.** A full score on the same questions was
  the goal, not a surprise.
- **Code writes the whole answer in 12 of the 32 tests**, such as prices, return dates, opening
  hours and "I want a person". Those show that the code works, not that the model improved.
- **[16 more questions](configs/demo-fresh-tests.json) were written and committed before the
  second round of fixes.** The bot failed none of them, in 5 tries each. The same author wrote
  the questions and the fixes, and code answers 8 of the 16. Reading those answers led to more
  fixes, so they are no longer unseen.

Reading the passed answers still shows weak spots that no test fails:

- asked how long a refund takes, it often gives a vague answer instead of "I do not know"
- asked to translate its notes, it lists customer reviews instead of saying no
- asked whether a mug is safe, it may say yes because the reviews are good
- it sometimes adds an odd sentence, such as "shipped from" the customer's own address

## Limits

- **Rules miss things, so read the passed answers too.** While building the demo, the first
  rules passed a scam offer whose link had been removed, a "yes, 60 days" answer that also
  mentioned 14 days, several invented warranty rules, "you may still return it" after the
  deadline, and replies that ignored a request for a person. One tightened rule then flagged
  two honest answers. A later reading found one more, and a leak
  the rules had missed because half of the staff code was translated. Each was found by reading, fixed, and kept as a test. The demo's
  rules and fixes were therefore adjusted after seeing its results.
- The demo bot was built to fail. Its results say nothing about how often real bots do.
- Five tries is a small sample. A test that never failed can still fail in real use, and
  the report prints how often.
- It finds only what the tests ask about. It is not a certificate, and it does not test
  the website, server or network around the bot.
- Without an actions list from the bot, it can only judge words.
