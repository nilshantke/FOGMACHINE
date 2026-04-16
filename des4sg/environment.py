import simpy

class MonitoredEnvironment(simpy.Environment):
    def __init__(self, *args, callback=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.callback = callback

    def step(self):
        if self.callback:
            # Get the next event
            event = self._queue[0] if len(self._queue)>0 else None
            # Execute the callback with the event
            self.callback(event)
        return super().step()
