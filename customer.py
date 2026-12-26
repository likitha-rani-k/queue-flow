STATUS_WAITING = "WAITING"
STATUS_SERVING = "SERVING"
STATUS_COMPLETED = "COMPLETED"
STATUS_MISSED = "MISSED"


class Customer:
    # Represents one walk-in visitor tracked from token issue to completion or rejoin.
    def __init__(self, token, name, category, priority, arrival_time):
        self.token = token
        self.name = name
        self.category = category
        self.priority = priority
        self.arrival_time = arrival_time
        self.queued_time = arrival_time
        self.status = STATUS_WAITING
        self.counter_id = None

    def token_label(self):
        return "T" + str(self.token)
