def load_model():
    with open("reading_time_model.txt", "r", encoding="utf-8") as f:
        values = list(map(float, f.read().split(",")))

    w0, w1, w2, w3, max_x1, max_x2, max_x3 = values
    return w0, w1, w2, w3, max_x1, max_x2, max_x3


def predict_reading_time(word_count, prev_avg_wpm, prev_completion_rate):
    w0, w1, w2, w3, max_x1, max_x2, max_x3 = load_model()

    x1 = word_count / max_x1
    x2 = prev_avg_wpm / max_x2
    x3 = prev_completion_rate / max_x3

    prediction = w0 + w1 * x1 + w2 * x2 + w3 * x3

    return round(prediction, 2)


if __name__ == "__main__":
    word_count = float(input("Enter word count: "))
    prev_avg_wpm = float(input("Enter previous average WPM: "))
    prev_completion_rate = float(input("Enter previous completion rate: "))

    predicted_time = predict_reading_time(word_count, prev_avg_wpm, prev_completion_rate)
    print(f"Predicted reading time: {predicted_time} minutes")