Personalized Reading System


📌 About the Project


This project is a web-based reading system that helps users read books in a smarter way. It estimates how much time a user will need to read a book and gives recommendations based on their reading behavior.



The system becomes more accurate over time as it learns how fast or slow the user reads.

🎯 Goal of the System


The main goal of this system is to:

Help users know how long a book will take to read

Track reading progress

Provide personalized book recommendations

Improve reading efficiency using simple machine learning

⚙️ How the System Works (Simple)
User logs into the system

User selects a book and starts reading

System tracks reading time and progress

System estimates reading time based on word count

After reading, system updates user reading speed

Future book predictions become more personalized

System recommends books based on:

Reading speed

Categories

Authors

Past reading behavior

🧠 System Output for User
Estimated reading time for each book

Personalized reading experience

Smart book recommendations

Reading progress tracking

📂 Project Structure


🔹 Frontend (UI part)


Handles what user sees and interacts with

templates/ → HTML pages (UI)

static/ → CSS, JS, images

🔹 Backend (Logic part)


Handles system processing and data

app.py → Main backend file (Flask)

db.py → Database connection

Routes → login, reading, recommendation, admin

🔹 Database


Stores system data

Users

Books

Categories

Reading progress

🔹 Machine Learning (ML part)
ml/reading_time_model.txt → trained model

ml/dataset.csv → dataset used for training

ML logic inside app.py



Used for:

Predicting reading time

Adjusting prediction based on user behavior

🚀 Technologies Used
HTML, CSS, JavaScript

Python (Flask)

MySQL

PyPDF2 (for word count)

Basic Machine Learning (Linear Regression)
