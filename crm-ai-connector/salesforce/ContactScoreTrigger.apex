// Reference code for the Salesforce side of the contact-creation webhook.
//
// Salesforce doesn't allow HTTP callouts directly inside a trigger, so this
// is split into two pieces that you create as two separate metadata
// components in Setup (not as a single file):
//
//   1. An Apex Trigger named ContactScoreTrigger (the block below labeled
//      "TRIGGER") - fires after insert, just collects the new Contact Ids.
//   2. An Apex Class named ContactScoreCallout (the block below labeled
//      "CLASS") - does the actual async HTTP callout via @future(callout=true).
//
// Setup steps:
//   1. Setup > Security > Remote Site Settings > New Remote Site.
//      Remote Site URL: your current ngrok HTTPS origin, e.g.
//      https://abcd1234.ngrok-free.app (no path, just the origin).
//      This MUST be updated every time your ngrok URL changes (free ngrok
//      URLs rotate on every restart).
//   2. Setup > Apex Classes > New, paste the CLASS block, Save.
//      Replace WEBHOOK_URL and WEBHOOK_SECRET below with your real values -
//      WEBHOOK_SECRET must exactly match WEBHOOK_SECRET in your app's .env.
//      Do not commit your real secret value into this file in git; keep the
//      placeholders here and only put the real values directly in Salesforce.
//   3. Setup > Apex Triggers > New, paste the TRIGGER block, Save.
//   4. Create a new Contact in Salesforce (or run the Data Import Wizard
//      again) and check Setup > Apex Jobs to see the future job run, and
//      your app's terminal / ngrok traffic inspector for the inbound call.

// ===== TRIGGER: ContactScoreTrigger.trigger =====
trigger ContactScoreTrigger on Contact (after insert) {
    List<Id> newContactIds = new List<Id>();
    for (Contact c : Trigger.new) {
        newContactIds.add(c.Id);
    }
    if (!newContactIds.isEmpty()) {
        ContactScoreCallout.notifyWebhook(newContactIds);
    }
}

// ===== CLASS: ContactScoreCallout.cls =====
public class ContactScoreCallout {
    // Replace with your current ngrok HTTPS URL + /webhooks/salesforce.
    private static final String WEBHOOK_URL = 'https://YOUR-NGROK-SUBDOMAIN.ngrok-free.app/webhooks/salesforce';

    // Must exactly match WEBHOOK_SECRET in your app's .env. Set this value
    // directly in Salesforce - don't put your real secret in version control.
    private static final String WEBHOOK_SECRET = 'YOUR_WEBHOOK_SECRET_HERE';

    @future(callout=true)
    public static void notifyWebhook(List<Id> contactIds) {
        List<String> idStrings = new List<String>();
        for (Id cid : contactIds) {
            idStrings.add(String.valueOf(cid));
        }

        Map<String, Object> body = new Map<String, Object>{ 'contactIds' => idStrings };

        HttpRequest req = new HttpRequest();
        req.setEndpoint(WEBHOOK_URL);
        req.setMethod('POST');
        req.setHeader('Content-Type', 'application/json');
        req.setHeader('X-Webhook-Secret', WEBHOOK_SECRET);
        req.setBody(JSON.serialize(body));
        req.setTimeout(10000);

        Http http = new Http();
        try {
            HttpResponse res = http.send(req);
            System.debug('Webhook response: ' + res.getStatusCode() + ' ' + res.getBody());
        } catch (CalloutException e) {
            // Callouts from triggers run async - errors here never surface to
            // the user who created the Contact. Check Setup > Apex Jobs for
            // failures, and the polling fallback will pick up anything missed.
            System.debug('Webhook callout failed: ' + e.getMessage());
        }
    }
}
