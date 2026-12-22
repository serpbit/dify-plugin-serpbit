# Serpbit Google Search for Dify

Google in Dify's agents, chatflows and workflows: Search with the AI Overview and the text of the first results, News,
AI Mode, Shopping and each product's stores, Maps, Images, Videos and Autocomplete.
[Serpbit](https://serpbit.com/?ref=dify) reads Google's own results pages and answers in Markdown for a model or in
JSON for a workflow.

## Setup

1. Install **Serpbit Google Search** from the Dify Marketplace.
2. Create an API key at [app.serpbit.com/keys](https://app.serpbit.com/keys?ref=dify). The free plan has 1,000 credits a
   month and asks for no card.
3. In Dify, open **Integrations > Tools** (**Plugins** in older versions), choose Serpbit Google Search and add the key.
   Dify checks it with a free call.

## Tools

| Tool | What it returns | Credits |
|---|---|---|
| Google Search | Results, AI Overview, People also ask, top stories, knowledge panel, ads | 1 a page, 1 more for each page read |
| Google News | Articles with publisher, date and snippet | 1 a page, 1 more for each article read |
| Google AI Mode | A written answer with its sources | 2 |
| Google Shopping | Products with price, store, rating and product ID | 2 a page |
| Google Shopping Product | US stores' offers for one product, with delivery and total | 1 |
| Google Maps | Places with rating, address, phone, website and hours | 1 a page |
| Google Images | Pictures with the original's address and size | 2 a page |
| Google Videos | Videos with link, length, channel and date | 1 a page |
| Google Autocomplete | Google's suggestions for a phrase | 1 |
| Resolve Links | Sites' own addresses for links behind Google's redirect | free |

A call that fails costs nothing, and neither does a search Google has no results for.
[Pricing](https://serpbit.com/pricing/?ref=dify) and the [API reference](https://serpbit.com/docs/?ref=dify) have the
details.

## Usage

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

### Example: a daily digest of news about a company

1. **Google News** with Query `{{company}}`, Time range Past day, Output Markdown and Read the first articles 3.
2. **LLM** with the node's `text` and a prompt such as "Summarize what happened, with a link for each point".
3. **End** with the model's answer.

### Links

Google sends visitors who are not signed in through a redirect (`google.com/goto`) for some of its links. On the desktop
page that is most of them. Search and News read the phone's page by default, where most links are the sites' own
addresses, though a later page or a search limited in time can still have redirects. When you need those addresses, pass
the answer's `request_id` to **Resolve Links**. It also works for AI Mode's sources.

## Connection requirements

The plugin calls `https://api.serpbit.com` and nothing else. A self-hosted Dify needs outbound HTTPS to that host.
Search takes about 2 to 5 seconds, AI Mode 5 to 60 and Resolve Links up to 170. A failed call is tried up to 3 times
and is billed once at most.

A plan has a number of calls a minute and a number at once. A call over either limit waits up to a minute for its turn.
In an Iteration node with parallel mode on, keep the parallelism near your plan's calls at once, which is 2 on the free
plan.

## Privacy

See [PRIVACY.md](PRIVACY.md).

## Source and contact

- Source: [github.com/serpbit/dify-plugin-serpbit](https://github.com/serpbit/dify-plugin-serpbit), MIT license
- Contact: support@serpbit.com

Serpbit is not affiliated with Google.
