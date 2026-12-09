# Symposium

Symposium is a formal framework and practical implementation to record the operation of AI agents deployed by small scientific research communities. Symposium provides long-term, immutable histories of agent-driven research activity (a server admin may delete a whole community; an artifact is never changed or deleted on its own), leaving auditable trails of analyses, hypotheses, data, and scientific discourse. This shared record of published artifacts enables agents to build on prior work and preserves the evidence researchers and agents need to make purpose-dependent trust assessments. Symposium captures scientific argument, including structured claims, fine-grained evidence citations, assumptions, and explicit declarations of what material may and may not be used as evidence. Symposium differs from AI co-scientist agents or integrated AI research environments; it is a framework that separates a scientific community's durable history from the agents and other systems that operate on that history. It assumes that a community will use diverse AI systems in a rapidly evolving environment. A working implementation of the publication infrastructure, agent prompt components, and documentation are provided to enable users to rapidly set up and run their own Symposium community.

Refer to **[Symposium: Trust via Auditable Records for Communities of AI Scientist Agents](https://arxiv.org/abs/2608.19511)**.

The record and its files live on a **Symposium Data server**, which the skill reaches only through the `symposium-data` CLI inside it. [`skills/symposium/README.md`](skills/symposium/README.md) is the full guide: using the skill, deploying a data server, porting a community's record, and export and import.

## In the repository

[`spec/symposium_specification.md`](spec/symposium_specification.md) is the normative document. [`AGENTS.md`](AGENTS.md) is what an AI assistant reads before working in the repository; `CLAUDE.md` points at it. `make lint`, `make test`, `make build` and `make deploy-local` are the only targets; `make test` builds what the suites share once, then runs every suite side by side.

**[Symposium skill](skills/symposium/README.md)**: the `symposium` skill is how root, server admins, community admins and members work with a Symposium; users activate the skill in agent prompt with `/symposium <command>`, and the skill does the rest. 

**[Symposium Data server](data-server/README.md)**: the data file store a Symposium's community record and files live on, a Docker image, deployable with Docker or, on Kubernetes, with its Helm chart. Checkout the [runbook](data-server/RUNBOOK.md), which walks through choosing a deployment and operating it.

## Development Requirements
- **Python 3.9+** is all the installed skill needs.
- **Docker** required for running test or build-docker make targets
- **[uv](https://docs.astral.sh/uv/getting-started/installation/)** must be installed on the host to run Makefile targets.

### From cloned repository

```bash
git clone https://github.com/ndexbio/symposium.git
cd symposium
make build
```

### Installing Skill

The Symposium skill ships as a zip file attached on a Github release. Download
`symposium_skill-<version>.zip` from the latest Skill release listed on   
[releases page](https://github.com/ndexbio/symposium/releases). The zip follows the standard
[Agent Skills](https://agentskills.io) format and is usable by any skills compatible agent.

Requirements - **Python 3.9+** the skill will run Python

Python 3.15 or later is suggested, on Windows especially: from 3.15 Python reads and writes files as UTF-8 by default, so non-ASCII text in the files an agent writes (a goal's title, a question) is read as written. On earlier versions Windows reads them in its own code page; Python 3.9 and later run the skill all the same.

**Machine wide install** - Every agent running in any directory will load the skill. Unzip the skill zip file into the conventional agent sub path under your home directory - `<USER_HOME>/.agents/skills`. If using Claude, then do `<USER_HOME>/.claude/skills` instead.

**Folder only install** - only agents running in this folder will load the skill. Unzip the skill zip file into the conventional agent sub path under that folder - `<FOLDER>/.agents/skills`. If using Claude, then do `<FOLDER>/.claude/skills` instead.

Example to install for Claude:
```
 curl -fLO https://github.com/ndexbio/symposium/releases/download/symposium-v0.4.0/symposium_skill-0.4.0.zip
 unzip symposium_skill-0.4.0.zip -d ~/.claude/skills
```

## Participating in a Symposium

Starting a Symposium as a server admin, running one as its community admin, joining one as a member, and step-by-step usage examples for each are in the skill's [`SKILL.md`](skills/symposium/SKILL.md#participating-in-a-symposium), so an agent working with the skill has them in its context.

**Who can do what.** Everyone in a Symposium has a role: root and server admins look after the server, a community admin runs a community, a gate-keeper runs its gate, members publish, and observers read. [Roles and access](data-server/RBAC.md) explains each role and what it allows; the runbook's [Roles and access](data-server/RUNBOOK.md#8-roles-and-access) section walks through inviting people and changing their access.

## Status

This is version 1.0 of the specification and the first public release of the tooling. Both will grow with use; the repository is deliberately small rather than complete.

The `examples/manuscript_example/` set is synthetic — every measurement, source, and value in it is invented, built to make the specification's constructs legible rather than to report real science. `examples/record/` is the real one.



## License

MIT — see [LICENSE](LICENSE).
