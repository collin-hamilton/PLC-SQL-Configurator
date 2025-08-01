"""simple script for manually verifying plc read and write operations."""

from pycomm3 import LogixDriver, CommError

# network address of the plc including slot
PLC_ADDRESS = '10.1.5.252/0'
# tag to write a value to
SEND_TAG    = 'SQL_Order'
# tag to read back for confirmation
READ_TAG    = 'Active_Order'
# value that will be written during the test
VALUE_TO_SEND = 1

def main():
    """connect to the plc, write a value and then read a tag back."""
    try:
        with LogixDriver(PLC_ADDRESS) as plc:

            # write the test value
            write_result = plc.write((SEND_TAG, VALUE_TO_SEND))
            if write_result.error is None:
                print(f"wrote {write_result.value} to '{write_result.tag}'")
            else:
                print(f"failed to write '{write_result.tag}': {write_result.error}")

            # read back the confirmation tag
            read_result = plc.read(READ_TAG)
            if read_result.error is None:
                print(f"'{read_result.tag}' = {read_result.value}")
            else:
                print(f"failed to read '{read_result.tag}': {read_result.error}")

    except CommError as e:
        print(f"communication error: {e}")

if __name__ == '__main__':
    # run the manual test when executed directly
    main()
