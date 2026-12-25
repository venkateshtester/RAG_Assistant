import { BasePage } from './BasePage';

export class ShopPage extends BasePage {
  readonly path = "/shop.php";
  readonly styleThatFeelsUniquelyYouHeading = this.page.getByRole('heading', { name: 'Style that feels uniquely you.' });
  // agent: new locators go above this line
}
