# Privacy policy of the Serpbit plugin for Dify

**What the plugin sends.** When a tool runs, the plugin sends the tool's parameters and your Serpbit API key to Serpbit's
API at `https://api.serpbit.com`, over HTTPS. For a Google tool the parameters are your query and options such as the
country or the location. For a browser tool they are the address to open, the elements to click and the text to type. The
plugin sends nothing to any other address.

**What others see.** Serpbit asks Google for the results without your name, IP address or account. The browser opens a
site from a residential IP address in the chosen country, not from yours. The site sees what any visitor's browser shows
it, and receives what the tools type into its forms. If a Cloudflare Turnstile or reCAPTCHA v2 widget stays unsolved in a
Chrome session, Serpbit asks an outside solving service for the answer. That service gets the page's address and the
widget's public key, and nothing about you.

**What the plugin stores.** Nothing. It writes no logs, files or data of its own. Dify stores your API key encrypted and
keeps the inputs and outputs of your apps under its own policy.

**What Serpbit keeps of Google searches.** Serpbit is the third party that receives your queries. It does not store
queries or results on disk. To give the same answer back without charging again, an answer stays in the server's memory
for up to a day. For each request Serpbit records the time, the API key used, the status, the number of pages and
results, the duration and the amount of data, and deletes these records after 13 months.

**What Serpbit keeps of browser sessions.** For billing, Serpbit records each session's time, API key, country, browser,
duration and traffic. It does not store the pages, the text typed or the screenshots, and it does not record the session.
The browser's cookies and data are deleted when the session ends. The one exception is a saved profile: if you put its ID
in the tool's settings, its cookies and sign-ins are stored encrypted at Serpbit until you delete the profile. A server
log can name a site that the acceptable use policy blocks or whose check failed.

**The live view link.** Whoever has it can watch the browser and use it until the session ends. The plugin puts it in the
variable `live_view_url`, and in the text only when the app's author turns that on.

The plugin does not collect personal data. If you put personal data into a query, an address or a text to type, it is
sent to Serpbit as part of that call, and to the site when it is typed there. Don't have a model type passwords: Dify
keeps the inputs of tools in its logs.

Serpbit's full policy: <https://serpbit.com/privacy/?ref=dify>. Questions: support@serpbit.com.
