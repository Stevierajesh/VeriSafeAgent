# New Predicates Documentation

This directory contains predicates files for new Android applications added to the VeriSafeAgent dataset.

## Files

### com.example.inventory.json

**Application:** Android Kotlin Compose Inventory Management App

**Filename:** must match the app's package name — the loader reads
`./dataset/predicates/{app_name}.json`. An earlier copy of this file named
`InventoryApp.json` was never loaded and has been removed.

**Repository:** `basic-android-kotlin-compose-training-inventory-app`

**Description:** 
Comprehensive predicates for the Inventory Management app - a training application built with Kotlin and Jetpack Compose. The app demonstrates modern Android development practices including MVVM architecture, Room database integration, and Compose UI.

**Key Features Captured:**
- **Screens/Navigation:** Home, ItemEntry, ItemDetails, ItemEdit
- **Inventory Management:** Item list display, stock status tracking, quantity management
- **User Actions:** Add, edit, delete, and sell (reduce quantity) items
- **Form Validation:** Input validation for item creation and editing
- **UI Components:** Top app bar, floating action button, dialogs, cards, text fields
- **Data Formatting:** Currency formatting based on device locale

**Predicate Categories (12 total):**

1. **CurrentScreen** - Tracks which screen is currently active in the app
2. **InventoryListState** - Represents the state of the item list (empty or with items)
3. **ItemInformation** - Details about a specific item (id, name, price, quantity)
4. **ItemStockStatus** - Stock availability of items (in stock or out of stock)
5. **FormValidationState** - Validation status of item input forms
6. **ItemFormInputs** - Current input values in the entry/edit forms
7. **ItemActions** - Available and enabled actions for items
8. **DeleteConfirmationDialog** - State of the delete confirmation dialog
9. **CurrencyFormatting** - Currency formatting information
10. **TopAppBar** - Top app bar state and navigation options
11. **FloatingActionButton** - Visibility and action of the floating action button
12. **HomeScreenLayout** - Layout and content state of the Home screen

**Variables:** 42 total variables across 12 categories

**Data Types Used:**
- Text (descriptions, names, symbols)
- Number (IDs, quantities, prices, counts)
- Boolean (flags for visibility, validity, enabled state)
- Enum (screen names, status values, actions, states)
- Date (potential for timestamps)

**Application Architecture:**
- **Data Layer:** Item entity with Room database
- **ViewModel Layer:** HomeViewModel, ItemEntryViewModel, ItemDetailsViewModel, ItemEditViewModel
- **UI Layer:** Jetpack Compose screens with reactive state management
- **Navigation:** Compose Navigation with typed routes

**Related Files in Source:**
- `/basic-android-kotlin-compose-training-inventory-app/app/src/main/java/com/example/inventory/data/Item.kt`
- `/basic-android-kotlin-compose-training-inventory-app/app/src/main/java/com/example/inventory/ui/home/HomeViewModel.kt`
- `/basic-android-kotlin-compose-training-inventory-app/app/src/main/java/com/example/inventory/ui/item/ItemDetailsViewModel.kt`
- `/basic-android-kotlin-compose-training-inventory-app/app/src/main/java/com/example/inventory/ui/item/ItemEntryViewModel.kt`
- `/basic-android-kotlin-compose-training-inventory-app/app/src/main/java/com/example/inventory/ui/item/ItemEditViewModel.kt`
- `/basic-android-kotlin-compose-training-inventory-app/app/src/main/java/com/example/inventory/ui/navigation/InventoryNavGraph.kt`

**Usage Notes:**
- The predicates are designed to support test automation and UI verification
- Form validation predicates can be used to verify that the Save button is appropriately enabled/disabled
- Stock status predicates help track inventory levels and availability
- Navigation predicates support screen transition testing
- Action predicates define what operations are available in each state
