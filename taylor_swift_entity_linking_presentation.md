# Presentation Notes: Building an Agentic Entity Linking Pipeline

## Overview
This project focuses on building a robust, context-aware **Entity Linking (EL)** pipeline. Entity Linking is the process of identifying entity mentions in raw text (like people, places, or organizations) and resolving them to unique identifiers in a Knowledge Base (in our case, Wikidata). 

We adapted the default lab (which focused on Irish politicians) to a custom domain: **Taylor Swift Collaborators**.

---

## Step-by-stepß

### Step 1: Changing the Domain via SPARQL
**What we did:** We rewrote the Wikidata SPARQL query to extract a new Knowledge Base.
**Details:**
- Instead of querying for politicians, we targeted Taylor Swift (Wikidata ID `Q26876`) and extracted entities connected to her through collaborative relationships (producers, featured artists, co-writers).
- We limited the results to 500 entities to keep the local Knowledge Base lightweight but comprehensive.
- **Why it matters:** This shows how the entire pipeline is data-agnostic. By simply changing the source data query, the entire system instantly adapts to a entirely different industry (Music instead of Politics).

### Step 2: Alias Expansion
**What we did:** We augmented the Knowledge Base with multiple surface forms (names) for each entity.
**Details:**
- In the real world, people are rarely referred to by their exact official Wikidata label. For example, "Taylor Swift" might just be called "Taylor".
- We created a two-pronged approach:
  1. **Manual Rules:** Generated programmatic aliases by removing extended titles like "feat." or taking just the first name.
  2. **Wikidata Fetching:** Automatically hit the Wikidata API to pull official aliases stored in the global graph.
- **Why it matters:** This vastly improves the recall of our spotter. It ensures we don't miss a mention just because the author used a common nickname.

### Step 3: Fuzzy Text Spotter (Punctuation & Accents)
**What we did:** We upgraded the text annotator to handle messy, real-world text formatting.
**Details:**
- The baseline exact-string matcher would fail if an author wrote "Taylor-Swift" or "José".
- We introduced a normalization function using Regular Expressions (Regex) and Unicode ASCII conversion.
- It strips out accents ("é" -> "e") and standardizes punctuation/spacing before attempting to match the text against our surface form index.
- **Why it matters:** Real text is noisy. This step bridges the gap between clean database records and messy human writing.

### Step 4: Semantic Candidate Retrieval (Vector Embeddings)
**What we did:** We replaced string-matching retrieval with a Vector-based Semantic Search.
**Details:**
- We integrated the `sentence-transformers` library, specifically using the `all-MiniLM-L6-v2` model.
- This model converts artist names into dense mathematical vectors (embeddings).
- When a mention is found in the text, we convert the mention to a vector and find the closest matching entities in our Knowledge Base using Cosine Similarity.
- **Why it matters:** It handles misspellings and subtle variations much better than exact keyword matching, ensuring the correct candidates are bubbled up to the top of the list.

### Step 5: The Agentic Linker Integration (The Final Disambiguation)
**What we did:** We hooked up a complete end-to-end Entity Linking pipeline backed by a simulated LLM.
**Details:**
- We implemented a `MockLLMBackend` to demonstrate how an LLM evaluates linker prompts. (In a production environment, this is seamlessly swapped with an OpenAI/Anthropic API logic.)
- The newly built `run_agentic_linker` pipeline follows 4 automated steps:
  1. **Spot:** Find the exact character location of the mention in the text.
  2. **Retrieve:** Query the semantic `sentence-transformer` vector store for the top 3 mathematical candidate matches.
  3. **Prompt:** Dynamically craft an intelligent prompt displaying the surrounding sentence context, the mention, and the limited list of candidates (to prevent LLM hallucinations).
  4. **Generate:** The LLM actively chooses the right URI by analyzing the document context against the provided candidate metadata.
- **Why it matters:** This establishes a highly intelligent *Retrieval Augmented Generation (RAG)* pattern for Entity Linking. We rely on deterministic, computationally cheap retrieval for the heavy lifting, saving the slow/expensive LLM strictly for the nuanced disambiguation step.

### Step 6: Creating an Evaluation Set and Scoring the Linker
**What we did:** We built a local test suite to calculate the objective accuracy of our new Agentic Linker.
**Details:**
- We created a `tiny evaluation set` composed of four distinct test cases. Each case provides a sentence, a target mention (e.g., "Max Martin"), and a verifiable Ground Truth Wikidata URI. 
- We looped the End-to-End pipeline through the test set. 
- The system checks if the newly `Predicted URI` perfectly aligns with the `Expected URI` string. 
- **Why it matters:** This provides a measurable baseline metric (Accuracy percentage) for the entire operation. It turns the entity linker from a "hope-it-works" black box into a test-driven AI pipeline where we can conclusively prove model performance.

---
## Conclusion / Summary for Presentation
1. **Source Data:** Pull tailored data from Wikidata via SPARQL (Task 1).
2. **Expand:** Fetch auto-aliases and generate manual rules so we know all name variations (Task 2).
3. **Spot:** Find names in messy punctuation using a robust fuzzy regex spotter (Task 3).
4. **Retrieve:** Use Machine Learning (Vectors/Sentence-Transformers) to pull the most likely candidates (Task 4).
5. **Disambiguate:** Construct an LLM Agentic integration to make the final contextual choice (Task 5).
6. **Evaluate:** Prove the success of the pipeline empirically using an automated scoring test set (Task 6).