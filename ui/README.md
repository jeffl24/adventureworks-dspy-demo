# React Chat Client

This is a React application built with TypeScript and Vite. The project implements a simple chat client that interacts with a backend service to receive and send messages.

## Getting Started

To get started with the project, follow these steps:

1. **Clone the repository**:

   ```bash
   git clone https://gitlab.com/vividcloud/vc-internal/ai/application/ui.git
   cd ui
   ```

2. **Install Dependencies**:

   Make sure you have Node.js and npm installed on your machine. Then run:

   ```bash
   npm install
   ```

3. **Run the development server**:

   Start the Vite development server:

   ```bash
   npm run dev
   ```

4. **Build for production**:

   To build the app for production, use:

   ```bash
   npm run build
   ```

5. **Preview the production build**:

   To serve the production build locally, run:

   ```bash
   npm run preview
   ```

6. **Run the tests**:

   To run the application tests, use:

   ```bash
   npm test
   ```

## Project Structure

The project structure is organized as follows:

```
src/
  components/         # React components
    __tests__/        # Component test(s)
    MessageList.tsx
    MessageInput.tsx
    MessageItem.tsx
    SignedUrl.tsx
  hooks/                # Custom hooks
    __tests__/          # Hook test(s)
    useChat.ts
  lib/
    uth.tx
  types/                # Typescript types
    index.ts
  utils/                # Utility functions
    formatSource.ts
  App.tsx               # Main application component
  constants.tsx
```

## Key Dependencies

- **React**: Javascript library for building user interfaces.
- **Typescript**: Superset of Javascript that adds static types.
- **Vite**: Next-generation front-end build tool.
- **@microsoft/fetch-event-source**: Library for handling server-sent events (SSE).
- **aws-amplify**: We use the aws-amplify/auth to handle the OAuth flow with our Cognito User Pool  

## AWS Cognito Configuration

Configuration values relating to the authorization flow are set as environment variables in `.env`

```
VITE_COGNITO_POOL_ID=us-east-1_GSMjWxc95
VITE_COGNITO_CLIENT_ID=hvrqc605ph5aqnd1gvs9ho7t7
VITE_COGNITO_DOMAIN=vividcloud.auth.us-east-1.amazoncognito.com
VITE_IDENTITY_PROVIDER=VividCloudAD
```

These values were obtained from the VividCloudAzureAD User Pool in the VividCloud (422417259772) Account, and don't need to be changed unless we switch to a different User Pool. This allows anyone in the VividCloud Active Directory to login and access the application. 

Functionality related to Authorization is located in src/lib/auth.ts

The function configureAuth() configures the Amplify Auth component to use our User Pool and sets up a listener for the auth channel using Amplify Hub. We call configureAuth() in main.tsx. 

In App.tsx, we get the auth session. If the session does not have JWT tokens we reirect to the Cognito User Pool's hosted login page. This will ask the user to login with their Vivid Cloud account and will direct them to the VC AD login screen if they click the login button. 

In usechat.ts, any time we need to make a request to /private/rag/stream we get the current JWT from the auth session and add it to the request Authorization header. When we get the current token, Amplify automatically handles using the refresh token to obtain new authorization tokens if necessary. Amplify also handles exchanging the authorization code returned to the callback URL by Cognito during the authorization flow for tokens.

## Expanding the ESLint configuration

If you are developing a production application, we recommend updating the configuration to enable type aware lint rules:

- Configure the top-level `parserOptions` property like this:

```js
export default tseslint.config({
  languageOptions: {
    // other options...
    parserOptions: {
      project: ['./tsconfig.node.json', './tsconfig.app.json'],
      tsconfigRootDir: import.meta.dirname,
    },
  },
})
```

- Replace `tseslint.configs.recommended` to `tseslint.configs.recommendedTypeChecked` or `tseslint.configs.strictTypeChecked`
- Optionally add `...tseslint.configs.stylisticTypeChecked`
- Install [eslint-plugin-react](https://github.com/jsx-eslint/eslint-plugin-react) and update the config:

```js
// eslint.config.js
import react from 'eslint-plugin-react'

export default tseslint.config({
  // Set the react version
  settings: { react: { version: '18.3' } },
  plugins: {
    // Add the react plugin
    react,
  },
  rules: {
    // other rules...
    // Enable its recommended rules
    ...react.configs.recommended.rules,
    ...react.configs['jsx-runtime'].rules,
  },
})
```
