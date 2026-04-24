import os

from pycomm3 import CommError, LogixDriver

from plc_sql_core import parse_value, result_value

# network address of the plc including slot
PLC_ADDRESS = os.getenv("PLC_TEST_ADDRESS", "10.1.5.252/0")
# tag to write a value to
SEND_TAG = os.getenv("PLC_TEST_SEND_TAG", "SQL_Order")
# tag to read back for confirmation
READ_TAG = os.getenv("PLC_TEST_READ_TAG", "Active_Order")
# value that will be written during the test
VALUE_TO_SEND = parse_value(os.getenv("PLC_TEST_VALUE", "1"))

def main():
    """connect to the plc, write a value and then read a tag back."""
    try:
        with LogixDriver(PLC_ADDRESS) as plc:

            # write the test value
            write_result = plc.write((SEND_TAG, VALUE_TO_SEND))
            result_value(write_result, "write")
            print(f"wrote {write_result.value} to '{write_result.tag}'")

            # read back the confirmation tag
            read_result = plc.read(READ_TAG)
            value = result_value(read_result, "read")
            print(f"'{read_result.tag}' = {value}")

    except CommError as e:
        print(f"communication error: {e}")
    except RuntimeError as e:
        print(e)


if __name__ == "__main__":
    # run the manual test when executed directly
    main()
