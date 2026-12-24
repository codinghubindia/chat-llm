# People · Local employee chat

A Python demo for asking questions about 12 fictional employees. Streamlit provides the browser interface. Qwen2.5 1.5B Instruct runs on the CPU through llama-cpp-python. SQLAlchemy reads a local SQLite file. No API key, separate model server, Node.js or GPU setup is needed.

## Start on Windows 11

1. Install 64-bit [Python 3.12](https://www.python.org/downloads/release/python-31210/) for x64 if needed.
2. Extract the entire ZIP. Open the folder containing start.py in File Explorer, type powershell in the address bar and press Enter.
3. Run the following command.

```powershell
py -3.12 start.py
```

The first launch creates a private .venv folder, installs the packages in requirements.txt and downloads the public model file (about 1.12 GB) from Hugging Face. Allow a few GB of free disk space. The downloader checks the file against the original SHA-256 digest. Keep the terminal open. The browser should open [the local app](http://127.0.0.1:8501). Press Ctrl+C in the terminal to stop it. Use the same command next time. Once installed, inference and lookups work offline.

If the py command is missing, try python --version and use python start.py if it shows 3.12. If a DLL is missing, check that you have the x64 Microsoft Visual C++ runtime. If a model download is interrupted, rerun the startup command. To check an existing model or replace a damaged one, run py -3.12 download_model.py.

On Linux with Python 3.12, the venv module and C++ build tools, run python3.12 start.py. The non-Windows runtime builds from source and may take several minutes. The app uses four CPU threads by default.

## Try these questions

| Ask | Expected result |
| --- | --- |
| Who manages Arjun Rao? | Meera Nair |
| What is her work email? | meera.nair@example.com after the previous question |
| Tell me about Arjun | A choice between Arjun Rao and Arjun Sen. Repeat the request with the full name or ID. |
| Find E104 | Kiran Das |
| How many people work in HR? | 3 employees |
| Show backend developers in Bengaluru | Arjun Rao |
| Who reports to Meera Nair? | Four direct reports |

Open **Search details** under a result to see the interpreted filters. If the answer looks surprising, check those filters and retry with a full name or ID. A small model can misunderstand a request. This demo handles one question at a time with simple positive filters, one value per field. English is the intended input language. Simple pronoun follow-ups use the last single employee shown. New chat clears the last person and the conversation. The app keeps up to 20 exchanges per browser session.

## Follow a question through the code

1. **app.py** receives the question. Streamlit caches the local model and database engine. A lock serializes inference.
2. **planner.py** asks Qwen for a JSON action and a possible person. For “Who manages Arjun Rao?” the expected output is `{"action":"manager","person":"Arjun Rao"}`. Python checks names against the user text, resolves follow-ups, and extracts known team, city and role filters. No database rows are passed to the model.
3. **directory.py** creates the sample database once and opens query-only connections for lookups. SQLAlchemy binds values to a fixed set of queries. A manager lookup finds the employee and reads the row referenced by their manager ID. Counts use the database. List results are capped at 20.
4. **app.py** displays the returned fields and a short answer built from those records. There is no model-generated SQL or second model call.

To change the sample data, edit SAMPLE in directory.py, stop the app and rename demo.db so a fresh sample file can be created. Adjust FACETS in planner.py for new teams, roles or offices and update the welcome text in app.py. No model retraining is needed.

## Test

After the first launch, run the following from the extracted folder on Windows.

```powershell
.\.venv\Scripts\python.exe -m unittest -v
```

On Linux use .venv/bin/python -m unittest -v. The tests create a temporary database. The model test runs only when the weights are present.

## Limits for employee data

This is a single-user demo bound to the local computer. It has no login or per-user authorization. Anyone who can open the app can see the whole sample directory. Keep the demo data fictional. Before connecting company records, implement authentication, enforce row and field permissions on every lookup including counts, and use a read-only database account or restricted view. Treat all model output as untrusted. Keyword checks only help guide the demo.

## References

- [Qwen2.5 1.5B Instruct GGUF model and license](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF)
- [llama-cpp-python installation and JSON schema mode](https://llama-cpp-python.readthedocs.io/en/latest/)
- [Streamlit chat widgets](https://docs.streamlit.io/develop/api-reference/chat)
- [SQLAlchemy ORM guide](https://docs.sqlalchemy.org/en/20/orm/quickstart.html)
