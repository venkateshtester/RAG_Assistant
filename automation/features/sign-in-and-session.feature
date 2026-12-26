@sign-in-and-session
Feature: Sign-in and session

  # agent-hash: eede17509be703d6
  # TC-FR01-01 from testcases-2026-12-25-1328.xlsx, written by Agent 3.
  # Condition: a user with valid email and password opens the shop home
  @TC-FR01-01 @FR-01 @positive
  Scenario: TC-FR01-01 Verify sign in with valid credentials opens shop home
    Given the application is open

    # Step 1
    When Navigate to the sign in page
    Then The sign in form is displayed

    # Step 2
    When Enter the valid email and password
    Then The system accepts the input

    # Step 3
    When Click the sign in button
    Then The shop home page is opened

  # agent-hash: 42c403240d0e3516
  # TC-FR01-02 from testcases-2026-12-25-1328.xlsx, written by Agent 3.
  # Condition: a user with an invalid password shows an error
  @TC-FR01-02 @FR-01 @negative
  Scenario: TC-FR01-02 Verify invalid password shows an error
    Given the application is open

    # Step 1
    When Enter a valid email address
    Then The email field accepts input

    # Step 2
    When Enter an incorrect password
    Then The password field accepts input

    # Step 3
    When Click the sign in button
    Then An error is shown

    # Step 4 (look only): Verify the user remains on the sign-in page
    Then The user is still on the sign-in page
