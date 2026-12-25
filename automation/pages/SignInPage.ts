import { testData } from '../data/testData';
import { BasePage } from './BasePage';

export class SignInPage extends BasePage {
  readonly path = '/';
  readonly loginEmailInput = this.page.getByTestId('login-email-input');
  readonly loginPasswordInput = this.page.getByTestId('login-password-input');
  readonly loginSubmitBtn = this.page.getByTestId('login-submit-btn');
  readonly signInHeading = this.page.getByRole('heading', { name: 'Sign in' });
  readonly loginErrorMessage = this.page.getByTestId('login-error-message');
  // agent: new locators go above this line

  /** Precondition helper: sign in with the valid user and wait for the shop home. */
  async signIn(): Promise<void> {
    await this.loginEmailInput.fill(testData.VALID_EMAIL);
    await this.loginPasswordInput.fill(testData.VALID_PASSWORD);
    await this.loginSubmitBtn.click();
    await this.page.waitForURL('**/shop.php');
  }
}
