from intent_extractor import extract_intent

if __name__ == "__main__":
    query = "What meetings do I have tomorrow?"
    print("Running intent extractor for query:", query)
    intent = extract_intent(query)
    print("Final returned JSON:", intent)
