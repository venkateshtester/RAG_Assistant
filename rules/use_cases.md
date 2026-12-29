# Use-case rules (documents whose requirements are headings: UC-AB-002, its views, batch jobs)

## Enforced by code
- **R-U01** [code] A heading with a use case number starts a use case. A heading below it that names a view or an action (Create View, Delete User) is a requirement of its own; other headings below it, such as Error messages, are part of the view or use case they stand in. In a batch job document without such numbers, every job heading is a requirement.
- **R-U02** [code] Each table row, list item and sentence that states a rule is one criterion, with the headings above it inside the view. Other sentences are context: the agents read them, and they need no test of their own.
- **R-U03** [code] The use case is the section of all its views, so their test cases stay together. An ID such as UC-AB-002 means the whole use case with all its views.
- **R-U04** [code] A view with more than 6 rules becomes several requirements (UC-AB-002-CREATE, UC-AB-002-CREATE-P2), and each may get three conditions per rule instead of the usual 6 in total. The agents see the rules of the other parts, and test them only there.
- **R-U05** [code] What stands directly under the use case, such as the actor or a precondition, is given to each of its views as context. It is a requirement of its own only when it states a rule.
- **R-U06** [code] A screenshot belongs to the view it stands in, next to the rules around it. A view that has only screenshots is a requirement too.
- **R-U07** [code] Loading a document prints which headings became requirements, and any text it could not read. An ID that another loaded document already uses stops the load of that document, because one of the two would be lost.
- **R-U08** [code] A row that is too long for the search index is stored in several pieces, and Agent 1 still gets it whole. A row of an ID table that is too long stops the load, as before.
- **R-U09** [code] When a rule only moved to another number, because a row was added above it, the approved conditions move with it.

## Sent to the LLM
- **R-U10** [prompt] A criterion made from a field table describes one field. Test what its columns say: what happens when a mandatory field is empty, the longest allowed value and one character more, the allowed values, and that a read-only field cannot be changed. Write no condition only because a field exists.
