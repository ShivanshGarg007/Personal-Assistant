import zmq
import sys

def main():
    if len(sys.argv) < 2:
        print("Usage: python trigger.py <command>")
        print("Commands: screenshot, mcq, subjective, refresh, toggle_backend, etc.")
        sys.exit(1)
        
    context = zmq.Context()
    socket = context.socket(zmq.PUSH)
    socket.connect("tcp://127.0.0.1:5557")
    
    command = sys.argv[1]
    socket.send_string(command)
    print(f"Sent trigger: {command}")

if __name__ == "__main__":
    main()
