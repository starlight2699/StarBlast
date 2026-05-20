# StarBlast System Features Overview

Based on the provided Asterisk dialplan code, the StarBlast system is a comprehensive, feature-rich outbound voice broadcasting and group messaging platform. Below is an exhaustive list of the system's capabilities broken down by module.

## 1. Core Outbound Voice Broadcasting
- **Message Recording**: Users can record custom voice messages via phone with review, re-record, and append capabilities.
- **Group Broadcasting**: Send a single voice message to one or multiple pre-defined group lists.
- **Ad-Hoc Dialing**: Ability to manually enter a 10-digit phone number (with an optional extension) for one-off messaging without creating a group.
- **Smart Dialing Engine**:
  - Uses primary (`StarBlast`) and backup (`PedToRing`) SIP trunks for redundancy and reliability.
  - Automatically handles extensions (waits and dials DTMF extensions upon call answer).
  - **Answering Machine Detection (AMD)**: Distinguishes between a live human and voicemail based on the length and timing of the recipient's greeting.
- **Redial Logic**: Automatically redials failed or unanswered calls up to 3 times before marking them as undelivered.
- **Concurrency Control**: Manages lines to ensure pacing and correct outbound routing.

## 2. Account & Billing Management
- **Prepaid Credit System**: Tracks available call credits and prevents broadcasting if insufficient credits remain.
- **Low Balance Alerts**: Warns users before placing a broadcast if their credit balance drops below a specific threshold.
- **Automated Phone Payments**:
  - Allows users to securely purchase credits (from 250 to 10,000 credits) over the phone.
  - Collects Credit Card Number, Expiration, CVN, ZIP, and Street Address.
  - Uses **Speech-to-Text (STT)** to capture the user's street address vocally.
  - Processes payments via the Global Payments API integration.
  - Automatically generates and emails a payment receipt to the administration.

## 3. Email Management Interface (EMI)
Administrators and authorized users can manage the system entirely via structured emails sent to the platform.
- **Account Management**: Create new accounts, configure PINs, and delete accounts via email.
- **Group Management**: Add or edit groups, bulk-add phone numbers/extensions, and delete group members via email text parsing.
- **Credit Management**: Administrators can remotely add credits to existing accounts.
- **System Queries**: Request details of a specific account or a list of all accounts on the system.
- **Security & Alerts**: Verifies sender authorization. Forwards unauthorized emails or error reports to an admin for review.

## 4. Phone-Based Group Management
Users can fully manage their contact lists directly through the IVR.
- **Group Creation/Deletion**: Create new groups, delete groups, and record voice labels for groups.
- **Member Management**: Add, edit, and delete individual group entries.
- **Member Voice Tags**: Record a vocal name for each member in a group for easy identification during list reviews.
- **List Review**: Listen to a vocal readout of all members within a group.
- **Fax Group Lists**: The system can dynamically generate a formatted text document of a group's members, convert it to a TIFF image, and **fax it** to a user-provided 10-digit fax number.

## 5. Message History & Reporting
- **Message Archives**: Retains the 5 most recently sent messages for review.
- **Delivery Reports**: Tracks the delivery status of every outbound call.
- **Failure Notifications**: The system can proactively call the account manager to deliver an "undelivered report" detailing which members did not answer or failed to receive the broadcast.
- **Resend Capability**: Users can review failed deliveries and selectively **resend** the broadcast to individuals who missed it.
- **Recipient Copies**: Allows external recipients to call back into the system from their Caller ID and listen to past messages that were broadcast to them within the last week.

## 6. System Settings & Administration
- **User Settings**: Users can change their PIN, record their Account Name, and update the Manager's Phone Number/Extension.
- **Report Toggling**: Users can enable or disable automated delivery failure phone calls to the manager.
- **Admin Prompt Management**: Dedicated hidden menus for administrators to record, review, and delete system voice prompts.
- **AI TTS Integration**: Incorporates the Play.ht API to dynamically generate deep, authoritative system voice prompts from text, as well as fallback Speech-to-Text capabilities.