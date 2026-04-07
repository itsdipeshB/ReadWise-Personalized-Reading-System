import csv

# -----------------------------
# Load dataset
# -----------------------------
X1 = []   # word_count
X2 = []   # prev_avg_wpm
X3 = []   # prev_completion_rate
Y = []    # time_spent_minutes

with open("dataset.csv", "r", encoding="utf-8") as file:
    reader = csv.DictReader(file)

    for row in reader:
        X1.append(float(row["word_count"]))
        X2.append(float(row["prev_avg_wpm"]))
        X3.append(float(row["prev_completion_rate"]))
        Y.append(float(row["time_spent_minutes"]))

n = len(Y)

# -----------------------------
# Normalize features (important)
# -----------------------------
max_x1 = max(X1)
max_x2 = max(X2)
max_x3 = max(X3)

X1 = [x / max_x1 for x in X1]
X2 = [x / max_x2 for x in X2]
X3 = [x / max_x3 for x in X3]

# -----------------------------
# Initialize weights
# -----------------------------
w0 = 0.0
w1 = 0.0
w2 = 0.0
w3 = 0.0

learning_rate = 0.05
epochs = 2000

# -----------------------------
# Training using Gradient Descent
# -----------------------------
for epoch in range(epochs):
    dw0 = 0.0
    dw1 = 0.0
    dw2 = 0.0
    dw3 = 0.0
    total_loss = 0.0

    for i in range(n):
        prediction = w0 + w1 * X1[i] + w2 * X2[i] + w3 * X3[i]
        error = prediction - Y[i]

        total_loss += error ** 2

        dw0 += error
        dw1 += error * X1[i]
        dw2 += error * X2[i]
        dw3 += error * X3[i]

    # average gradients
    dw0 /= n
    dw1 /= n
    dw2 /= n
    dw3 /= n

    # update weights
    w0 -= learning_rate * dw0
    w1 -= learning_rate * dw1
    w2 -= learning_rate * dw2
    w3 -= learning_rate * dw3

    if epoch % 100 == 0:
        mse = total_loss / n
        print(f"Epoch {epoch}: MSE = {mse:.4f}")

# -----------------------------
# Save model
# -----------------------------
with open("reading_time_model.txt", "w", encoding="utf-8") as f:
    f.write(f"{w0},{w1},{w2},{w3},{max_x1},{max_x2},{max_x3}")

print("Model trained successfully.")
print("Model saved to reading_time_model.txt")