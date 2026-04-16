import logging
import csv
from des4sg.utils import seconds_to_time

class SimpyLogger:
    def __init__(self, env, log_file, log_level=logging.INFO, log_to_console=False, enable_logging=False):
        self.enable_logging = enable_logging
        if self.enable_logging:
            self.env = env
            self.logger = logging.getLogger('SimpyLogger')
            if self.logger.hasHandlers():
                self.logger.handlers.clear()
            self.logger.setLevel(log_level)

            # Setup CSV file handling
            self.csv_file = open(log_file, 'w', newline='')
            self.csv_writer = csv.writer(self.csv_file)
            self.csv_writer.writerow(['Time', 'Message'])  # Write headers

            # Create a file handler with a simple message formatter
            fh = logging.FileHandler(log_file)
            fh.setLevel(log_level)
            formatter = logging.Formatter('%(message)s')
            fh.setFormatter(formatter)
            self.logger.addHandler(fh)  # This file handler is now redundant
            
            if log_to_console:
                # Create a console handler
                ch = logging.StreamHandler()
                ch.setLevel(log_level)
                ch.setFormatter(formatter)
                self.logger.addHandler(ch)
    
    def log(self, message):
        if self.enable_logging:
            formatted_time = seconds_to_time(self.env.now)
            formatted_message = f'{formatted_time}: {message}'
            self.csv_writer.writerow([formatted_time, message])
            self.logger.info(formatted_message)

    def close(self):
        if self.enable_logging:
            self.csv_file.close()  # Ensure to close the file when done

