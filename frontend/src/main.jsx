import React from "react";
import ReactDOM from "react-dom/client";
import App from "./App";
import "./index.css";
import { Auth0Provider } from "@auth0/auth0-react";

ReactDOM.createRoot(document.getElementById("root")).render(
  <Auth0Provider
    domain="dev-wqg4pkzn82xcku6t.us.auth0.com"
    clientId="o8oStPU2pnHxlq3mFj2YTX1vuBUhzB9J"
    authorizationParams={{
      redirect_uri: window.location.origin + "/",
      audience: "https://dev-wqg4pkzn82xcku6t.us.auth0.com/api/v2/",
    }}
  >
    <App />
  </Auth0Provider>
);
