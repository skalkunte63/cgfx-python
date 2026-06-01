class ConsoleOut:
    def __init__(m, end='\n'):
        m._end= end

    def __lshift__(m, value):
        print(value, end= m._end, flush=True)
        return m

cout= ConsoleOut()
chout= ConsoleOut('')
