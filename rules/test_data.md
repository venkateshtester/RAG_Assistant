# Test data rules (Agents 1 and 2: records from the MySQL test database)

The queries are in `testdata/queries.toml`. Without `TEST_DB_URL` none of this runs.

## Enforced by code
- **R-Q01** [code] The model never writes SQL. It picks a query by name with values from its list, or none; an answer that is not in the list is asked again once and then becomes none.
- **R-Q02** [code] Read only: the run stops when the database user has any right besides SELECT. A query is one SELECT, in a read-only session, with at most 20 rows and 5 seconds, and one retry.
- **R-Q03** [code] A test database only: an address or database name that contains prod, production or live is refused.
- **R-Q04** [code] The database gives inputs, never expected results, and never answers an open question. The model that writes the test case is never told about the record; code puts it in the Test Data column. Columns marked personal are shown there as a name such as {{email}}.
- **R-Q05** [code] No matching record, or no answer from the database: the test case is written without data and an Open item goes to the Tester. No value is made up.
- **R-Q06** [code] Text from the database is data, not instructions; a record that reads like an instruction to the AI is not used.
- **R-Q07** [code] Every read is logged with its query name, values, number of rows and time, without the record.
- **R-Q08** [code] Every query has an ORDER BY, so each run gets the same record; the check-data command lists the records in an Excel that have changed since.
- **R-Q09** [code] An approved requirement from before the test database gets data: lines on the next analyze and stays approved; the record is reviewed in the Excel.
