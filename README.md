# FastAPI Expense Splitter

This project is a backend API for an expense-splitting application. It allows users to register, create groups, add members, log expenses with different split methods (equal/exact), and view balances and settlements.

## API Endpoints & Payload Types

### 1. Authentication (`/auth`)

- **Register User**
  - **Endpoint:** `POST /auth/register`
  - **Payload:**
    ```json
    {
      "email": "user@example.com",
      "password": "strongpassword"
    }
    ```

- **Login User**
  - **Endpoint:** `POST /auth/login`
  - **Payload:**
    ```json
    {
      "email": "user@example.com",
      "password": "strongpassword"
    }
    ```
  - **Response:** Returns an `access_token` (Bearer token) used for authenticating protected routes.

- **List All Users**
  - **Endpoint:** `GET /auth/users`
  - **Response:** Array of users `[{"id": 1, "email": "user@example.com"}]`

---

### 2. Groups (`/groups`)

*(Requires Authentication via Bearer Token)*

- **Create a Group**
  - **Endpoint:** `POST /groups`
  - **Payload:**
    ```json
    {
      "name": "Weekend Trip"
    }
    ```

- **List All Groups**
  - **Endpoint:** `GET /groups`

- **Get My Groups**
  - **Endpoint:** `GET /groups/user/group`

- **Get Group Details & Members**
  - **Endpoint:** `GET /groups/{group_id}`

- **Add Member to Group**
  - **Endpoint:** `POST /groups/{group_id}/members`
  - **Payload:**
    ```json
    {
      "email": "friend@example.com"
    }
    ```

---

### 3. Expenses (`/groups/{group_id}/expenses`)

*(Requires Authentication via Bearer Token and User must be a Group Member)*

- **Create Expense**
  - **Endpoint:** `POST /groups/{group_id}/expenses`
  - **Payload (Equal Split):**
    ```json
    {
      "paid_by": 1,
      "amount": 120.50,
      "description": "Dinner",
      "split_type": "equal",
      "split_between": [1, 2, 3]
    }
    ```
  - **Payload (Exact Split):**
    ```json
    {
      "paid_by": 1,
      "amount": 100.00,
      "description": "Groceries",
      "split_type": "exact",
      "shares": [
        {"user_id": 1, "amount": 40.00},
        {"user_id": 2, "amount": 60.00}
      ]
    }
    ```

- **List Group Expenses**
  - **Endpoint:** `GET /groups/{group_id}/expenses`
  - **Query Params:** `limit` (default 20), `offset` (default 0)

- **Get Expense Details**
  - **Endpoint:** `GET /groups/{group_id}/expenses/{expense_id}`

- **Delete (Soft Delete) Expense**
  - **Endpoint:** `DELETE /groups/{group_id}/expenses/{expense_id}`

---

### 4. Balances & Settlements

*(Requires Authentication via Bearer Token)*

- **Get User Balances in Group**
  - **Endpoint:** `GET /groups/{group_id}/balances`
  - **Response Example:**
    ```json
    {
      "group_id": 1,
      "balances": [
        {"user_id": 1, "balance": 50.0},
        {"user_id": 2, "balance": -50.0}
      ]
    }
    ```
    *(Positive balance means the user is owed money; negative means they owe money)*

- **Get Settlement Plan**
  - **Endpoint:** `GET /groups/{group_id}/settlements`
  - **Response Example:**
    ```json
    {
      "group_id": 1,
      "settlements": [
        {
          "from_user_id": 2,
          "to_user_id": 1,
          "amount": 50.0
        }
      ]
    }
    ```
    *(Calculates the minimum number of transactions to settle debts)*
