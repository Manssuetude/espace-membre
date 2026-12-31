// Library API (EM-022), one module per sub-domain (EM-087).
import { libraryBooksApi } from "./books";
import { libraryQueueApi } from "./queue";
import { libraryLoansApi } from "./loans";
import { libraryWishlistApi } from "./wishlist";
import { libraryAlertsApi } from "./alerts";

export const libraryApi = {
  ...libraryBooksApi,
  ...libraryQueueApi,
  ...libraryLoansApi,
  ...libraryWishlistApi,
  ...libraryAlertsApi,
};
