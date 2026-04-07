Personalized Reading System


About the Project


This project is a web-based reading system that helps users read books in a smarter way. It estimates how much time a user will need to read a book and gives recommendations based on their reading behavior.
The system becomes more accurate over time as it learns how fast or slow the user reads.

Goal of the System:

1.The main goal of this system is to:

2.Help users know how long a book will take to read

3.Track reading progress

4.Provide personalized book recommendations

5.Improve reading efficiency using simple machine learning

How the System Works (Simple):

1.User logs into the system

2.User selects a book and starts reading

3.System tracks reading time and progress

4.System estimates reading time based on word count

5.After reading, system updates user reading speed

6.Future book predictions become more personalized

7.System recommends books based on:

a.Reading speed

b.Categories

c.Authors

d.Past reading behavior

System Output for User:

1.Estimated reading time for each book

2.Personalized reading experience

3.Smart book recommendations

4.Reading progress tracking

Project Structure:


🔹 Frontend (UI part)

1.Handles what user sees and interacts with

2.templates/ → HTML pages (UI)

3.static/ → CSS, JS, images

🔹 Backend (Logic part)

1.Handles system processing and data

2.app.py → Main backend file (Flask)

3.db.py → Database connection

4.Routes → login, reading, recommendation, admin

🔹 Database

1.Stores system data

2.Users

3.Books

4.Categories

5.Reading progress

🔹 Machine Learning (ML part)

1.ml/reading_time_model.txt → trained model

2.ml/dataset.csv → dataset used for training

3.ML logic inside app.py

Used for:

1.Predicting reading time

2.Adjusting prediction based on user behavior

Technologies Used:

1.HTML, CSS, JavaScript

2.Python (Flask)

3.MySQL

PyPDF2 (for word count)

Basic Machine Learning (Linear Regression)
