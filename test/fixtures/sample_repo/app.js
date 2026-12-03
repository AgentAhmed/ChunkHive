// Experimental JavaScript support fixture.
import { format } from "./format.js";

export class Cart {
  constructor() {
    this.items = [];
  }

  add(item) {
    this.items.push(item);
  }
}

function total(cart) {
  return cart.items.reduce((sum, i) => sum + i.price, 0);
}

const describe = (cart) => format(total(cart));
