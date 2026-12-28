# Greeting

A fixed text, so no model writes it. It says first that this is an AI, then that the call is recorded. Sarvam has no setting that keeps a caller from talking over it alone, only one for the whole call, and that would also keep them from interrupting Elefonto. So a caller can cut it short.

Sarvam translates the English text by itself whenever that is saved, and its Hindi differs from ours. Put the Hindi below back into all three of its Hindi fields after each change.

**Hindi (starting language)**

नमस्ते! मैं एलेफ़ोंटो हूँ, एक AI। यह कॉल रिकॉर्ड होगी। {{says_hi}}

**English**

Hello! I'm Elefonto, an AI. This call is recorded. {{says_en}}

The last sentence comes from our server (`SAYS` in `core/incoming.py`), because it depends on who rings. If our server doesn't answer, the agent uses its default, the one for the owner.

Other languages stay off until someone has read their greeting.
