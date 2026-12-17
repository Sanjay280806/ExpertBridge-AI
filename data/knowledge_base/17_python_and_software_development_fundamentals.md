# Python and Software Development Fundamentals

## What is Python? Why do developers use Python?
Python is a high-level, general-purpose programming language with readable syntax. It is used for automation, backend web development, data analysis and AI. At fictional Nexora Technologies, the ServiceDesk training backend uses Python 3.12 and FastAPI. Python runs instructions through an interpreter. A Python source file normally ends in .py.

## What are variables and data types?
A variable is a name referring to a value. Common Python types are int (whole number), float (decimal), str (text), bool (True or False), list (ordered collection), and dict (key-value mapping). Example: `name = "Arun"`, `count = 3`, `is_open = True`. A dictionary such as `{"title": "VPN setup", "status": "open"}` can represent a training service request.

## What are conditions, loops and functions?
A condition uses if, elif and else to choose what happens based on a test. A loop repeats an action, such as a for loop over a list. A function groups reusable logic, accepts inputs and can return a result. For example:

```python
def is_valid_title(title):
    return bool(title.strip())

print(is_valid_title("VPN setup"))  # True
print(is_valid_title("   "))      # False
```

This simple function rejects blank titles. It assumes its input is a string; a real API should validate input types as well.

## What are pip and a virtual environment?
pip installs Python packages. A virtual environment isolates dependencies for a project so they do not interfere with other projects. For a standalone approved Windows practice folder, create one with `python -m venv .venv` and run Python using `.venv\Scripts\python.exe`. Install packages only from approved dependency files and sources. Nexora's ServiceDesk application itself uses Docker Compose; follow NX-03 for its setup rather than installing arbitrary packages on the host.

## What are frontend, backend and full-stack development?
The frontend is what users interact with, such as web pages, buttons and forms. The backend handles business logic, authentication, APIs and data access. A full-stack developer works across both. Nexora's training application uses React and TypeScript for frontend, FastAPI for backend and PostgreSQL for storage. When a user submits a form, the frontend sends an API request, the backend validates it and stores the approved data.

## What is debugging? My Python code is not working.
Debugging means finding and correcting the cause of unexpected behavior. Read the error message, reproduce the issue with a small example, inspect inputs and variables, make one change, then rerun the test. A syntax error means Python cannot parse the code; a runtime exception happens during execution; a logic error produces a wrong result despite running. Do not paste credentials or customer data into a chat. Escalate unresolved issues per NX-15 after 20 minutes of safe troubleshooting, or immediately for security incidents.

## Beginner exercise and knowledge check
Write a function that counts open service requests in a list of dictionaries. Test an empty list, one open request and a mixture of open and closed requests. Expected counts: 0, 1 and the number of open requests respectively. Q: What does a function return? A: A result to its caller, or None if no return value is specified. Q: What is a bug? A: A defect causing incorrect or unexpected behavior. Ask your mentor to review your test evidence.

## Document control
NX-17 | Version 1.0 | Learning and Development | Backend development | Fictional internal training, pending project-team approval. Related: NX-03, NX-06, NX-10, NX-13, NX-15.
