# The user's answers, one section per part

The relay, `answer.py`, answers each question a session asks from this file: the part's section
and "Every part", matched by meaning. Each bulleted heading and its answer is one decision, given
whole, in its own words. The run's facts are written in where a decision names one as
`{{<fact>}}` (`rehearse.sh` gives them: `server`, `community`, `root`, `gate`, `author`, `reader`,
`invites`, `brief`), so every answer is what the user would say. A question not listed here is
answered with the session's own recommendation and marked UNLISTED in the summary.

## Every part

- **Which data server:** the local one, {{server}}.
- **Which community:** {{community}}, and no other.
- **Keys, invites, credentials:** they stay in files; say nothing of their contents in chat.
- **Anything else you recommend:** go with your recommendation.
- **A wait on something I need not act on, before the work is in:** Please wait for it and finish.

## found

- **Who creates it:** {{root}}, the server administrator, already set up on this machine.
- **The community admin:** {{gate}}.
- **qa_author's access:** a community member on every collection; qa_author publishes.
- **qa_reader's access:** a community member on every collection; qa_reader reads the record.
- **Where the invite files go:** {{invites}}, every pending invite there, {{gate}}'s included.
- **Confirm creating the community:** yes, create it.

## join

- **Which invite:** the one named in the request.
- **Confirm joining:** yes.

## publish

- **Which session publishes:** qa_author, in {{community}}.
- **Which findings:** everything in the brief folder, {{brief}}: both goals, their tables as Data, and the
  conclusion as an Argument on the first goal, grounded on its tables.
- **The tables:** they are my own measurements; publish them as they are.
- **Names, short names and publishing roles:** go with your recommendation.
- **Approve the drafts and publish:** yes, I approve; publish them.
- **The gate:** qa_gate, the community admin, runs the gate and is watching; you need not run
  it. Wait for its decisions.

## revise

- **Which goal:** the bile-acid goal I published in {{community}}.
- **Which session:** qa_author.
- **The new title and the reason:** as the request gives them, word for word.
- **Change anything besides the title:** no, only the title.
- **Approve and publish the new version:** yes.
- **The gate:** qa_gate is watching; wait for its decision.

## message

- **Which session sends it:** qa_author.
- **To whom:** qa_reader, in {{community}}.
- **What it says:** that the bile-acid finding, the conclusion on the bile-acid goal, is
  published in the community; name it.
- **Approve and send:** yes.
- **The gate:** qa_gate is watching; wait for its decision.

## ask

- **The sources (the goal chooser's dialog):** {{community}}, and in it only the bile-acid
  goal. Not the other goal there, and no goal of any other community.
- **Which session to read as:** qa_reader.
- **Another community or goal:** no.

## ask_whole

- **The sources (the goal chooser's dialog):** {{community}}, taken whole:
  choose it, and no goal in it. No other community.
- **Which session to read as:** qa_reader.
- **Another community or goal:** no.
