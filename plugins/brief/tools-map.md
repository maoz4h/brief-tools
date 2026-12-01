# Goal to tool map

Used by `/brief:onboard`. When something the user says (a goal in group 1, a project in group 2) matches a line here, don't ask whether it's a project and don't create one for it. Say in one or two plain lines that Brief has a tool for this and what it does, and offer to set it up after the interview. Record the answer in `.onboarding.md` ("First tool: <tool> (yes / later / no)"). Lesson 3 then uses that tool as its example. Never invent a tool that isn't listed here.

| When the user wants to | Tool | What it does, in plain words | Runs | How to get it |
|---|---|---|---|---|
| find a job, follow job openings | job-scout | every morning it reads public job boards, scores new roles against your profile, and sends you the good ones | in the cloud (a routine), plus your computer for boards that block the cloud | coming to brief-tools; today, from the template: https://github.com/maoz4h/job-scout-template (its PROMPT.md sets it up with you) |
| save or judge social-media videos and posts (reels, TikTok, YouTube, LinkedIn) | worth-it | paste a link and it says Focus, Later or Skip, with the real source and what to do with it | on your computer, when you use it (those sites block the cloud) | `/plugin install worth-it@brief-tools` |

A goal can match a tool and still be a real project (for example "build a job board" is a project, not a job search). If you can't tell, ask once: "Is this something you're building, or something you want help with?"
