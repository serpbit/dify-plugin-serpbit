# Serpbit Google Search and Browser for Dify

Two sets of tools for Dify's agents, chatflows and workflows:

- **Google**: Search with the AI Overview and the text of the first results, News, AI Mode, Shopping and each product's
  stores, Maps, Images, Videos and Autocomplete. [Serpbit](https://serpbit.com/?ref=dify) reads Google's own results
  pages and answers in Markdown for a model or in JSON for a workflow.
- **A cloud browser**: a real Chrome or Firefox that opens a page from the country you choose, returns its text, clicks,
  types and takes screenshots. It runs at Serpbit, not on your Dify server.

## Setup

1. Install **Serpbit Google Search and Browser** from the Dify Marketplace.
2. Create an API key at [app.serpbit.com/keys](https://app.serpbit.com/keys?ref=dify). The free plan asks for no
   card. It has 3,000 credits a month for the Google tools and 1 GB of traffic, once, to try the browser.
3. In Dify, open **Integrations > Tools** (**Plugins** in older versions), choose Serpbit and add the key. Dify checks it
   with a free call.

## Google tools

| Tool | What it returns | Credits |
|---|---|---|
| Google Search | Results, AI Overview, People also ask, top stories, knowledge panel, ads | 3 a page, or 1 with Results only; 1 more for each page read |
| Google News | Articles with publisher, date and snippet | 2 a page, 1 more for each article read |
| Google AI Mode | A written answer with its sources | 2 |
| Google Shopping | Products with price, store, rating and product ID | 5 a page |
| Google Shopping Product | US stores' offers for one product, with delivery and total | 2 |
| Google Maps | Places with rating, address, phone, website and hours | 2 a page |
| Google Images | Pictures with the original's address and size | 4 a page |
| Google Videos | Videos with link, length, channel and date | 2 a page |
| Google Autocomplete | Google's suggestions for a phrase | 1 |
| Resolve Links | Sites' own addresses for links behind Google's redirect | free |

10,000 credits are $1. You buy them once, from $10, and they don't expire. A call that fails costs nothing, and neither
does a search Google has no results for. [Pricing](https://serpbit.com/pricing/?ref=dify) and the [API reference](https://serpbit.com/docs/?ref=dify) have the
details.

### Usage

**In an agent.** Add the tools the agent needs, for example Google Search and Google News, and leave **Output** on
Markdown. The model writes the query and can set the country, language, location and time range. Pages, the number of
result pages to read and the device are yours to set in the tool's settings, so the model can't spend more credits than
you allow in a call.

**In a workflow.** Add a tool node, put a variable in **Query** and set **Output** to JSON. The node then has:

- `json`: a list with one item, the API's whole answer.
- `results`: the main list, such as the search results, places or products. Connect it to an Iteration node to handle
  the items one by one, or to a Code or Template node.

With Output on Markdown the answer is in `text`, and `results` is not set. A search with no results is an answer too:
`results` is then an empty list.

**Example: a daily digest of news about a company.**

1. **Google News** with Query `{{company}}`, Time range Past day, Output Markdown and Read the first articles 3.
2. **LLM** with the node's `text` and a prompt such as "Summarize what happened, with a link for each point".
3. **End** with the model's answer.

**Links.** Google sends visitors who are not signed in through a redirect (`google.com/goto`) for some of its links. On
the desktop page that is most of them. Search and News read the phone's page by default, where most links are the sites'
own addresses, though a later page or a search limited in time can still have redirects. When you need those addresses,
pass the answer's `request_id` to **Resolve Links**. It also works for AI Mode's sources.

**Results only.** This setting of Google Search returns the results without the AI Overview and the other blocks, for 1
credit a page instead of 3. It always reads the desktop page.

## Browser tools

| Tool | What it does |
|---|---|
| Browser Fetch | Opens one page and returns its text and links as Markdown, with a screenshot if you ask for it |
| Browser Open | Opens a page in a session that stays open, and returns the page and the session ID |
| Browser Navigate | Opens another address in the session |
| Browser Click | Clicks an element of the page by its number |
| Browser Type | Types text into a field by its number, and presses Enter if asked |
| Browser Snapshot | Reads the current page again |
| Browser Screenshot | Takes a picture of the page as a file |
| Browser Close | Ends the session and says how much traffic it used |

The browser spends the same credits by its traffic: 10 a MB, which is $1 a GB, after the free traffic. A page usually
takes 1 to 10 MB. A session is billed at least 1 MB, and at least 10 MB for each hour it is open.
[Browser prices](https://serpbit.com/browser-api/?ref=dify#browser-pricing) have the details.

**Read one page.** Browser Fetch is enough, in an agent or in a workflow: put the address in **URL** and use the node's
`text`. With **Screenshot** on, the picture is in `files`. The line "Page check" says whether the site's own page came
back.

**Work through several steps.** Give an agent Browser Open, Click, Type and Close, and the others as needed. Every page
comes back with its links, buttons and fields numbered, and the model picks the number. In a workflow, connect the
`session_id` of Browser Open to the nodes that follow, and end with Browser Close.

**Sessions.** An account has a number of sessions open at once and a longest session: 1 session of up to 15 minutes on the
free plan. Browser Fetch counts as a session while it runs. A session nobody uses ends after 10 minutes, for example when
an agent forgets to close it or a workflow fails halfway.

**What you decide and the model can't.** The browser, the length of the text, the screenshot, a saved profile and the
live view link are in the tool's settings. The model sees none of them.

**Watch or take over.** Browser Open has the variable `live_view_url`: a page where a person can watch the browser and use
it, for example to sign in. Whoever has the link controls the browser, so the text leaves it out unless you turn on
**Show the live view link**. Keep that off in an app that is open to the public.

**Use it carefully.** An agent with these tools reads pages written by others, and a page can hold text meant to mislead a
model. Don't give an agent both a saved profile with your sign-ins and the freedom to open any site, and let a person
confirm steps that buy, send or delete something. Serpbit's
[acceptable use policy](https://serpbit.com/acceptable-use/?ref=dify) applies: for example, no bulk or fake accounts, no
sign-ins to accounts that are not yours, and no buying of tickets for resale. Some sites, such as ticket sellers and
PayPal, are blocked.

**How the browser reaches a site.** It opens pages from a residential IP address in the chosen country. Where a site
checks its visitors, the browser waits for the check to pass. If a Cloudflare Turnstile or reCAPTCHA v2 widget stays
unsolved in a Chrome session, Serpbit has an outside solving service answer it, which adds 1 MB to the traffic. When a
site still refuses, "Page check" says so.

## Connection requirements

The plugin calls `https://api.serpbit.com` and nothing else. A self-hosted Dify needs outbound HTTPS to that host.
Search takes about 2 to 5 seconds, AI Mode 5 to 60, Resolve Links up to 170 and a browser tool usually 2 to 60. A failed
call of a Google tool is tried up to 3 times and is billed once at most. A browser tool's call is not repeated, because
the browser may have done what was asked.

A plan has a number of calls a minute and a number at once. A call over either limit waits up to a minute for its turn.
In an Iteration node with parallel mode on, keep the parallelism near your plan's calls at once, which is 2 on the free
plan.

## Privacy

See [PRIVACY.md](PRIVACY.md).

## Source and contact

- Source: [github.com/serpbit/dify-plugin-serpbit](https://github.com/serpbit/dify-plugin-serpbit), MIT license
- Contact: support@serpbit.com

Serpbit is not affiliated with Google.
