from pycomm3 import LogixDriver, CommError

PLC_ADDRESS = '10.1.5.252/0'
SEND_TAG    = 'SQL_Order'
READ_TAG    = 'Active_Order'
VALUE_TO_SEND = 1

def main():
    try:
        with LogixDriver(PLC_ADDRESS) as plc:

            write_result = plc.write((SEND_TAG, VALUE_TO_SEND))
            if write_result.error is None:
                print(f"Wrote {write_result.value} to '{write_result.tag}'")
            else:
                print(f"Failed to write '{write_result.tag}': {write_result.error}")

            read_result = plc.read(READ_TAG)
            if read_result.error is None:
                print(f"'{read_result.tag}' = {read_result.value}")
            else:
                print(f"Failed to read '{read_result.tag}': {read_result.error}")

    except CommError as e:
        print(f"Communication error: {e}")

if __name__ == '__main__':
    main()
