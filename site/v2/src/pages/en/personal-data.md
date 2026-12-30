<!--
name: AI and personal data: Russian 152-FZ and Kazakhstan law
nav: AI & personal data
title: AI and personal data: Russia's 152-FZ and Kazakhstan's privacy law
description: Can you upload customer data to ChatGPT and other cloud AI? What Russia's 152-FZ and Kazakhstan's personal data law say, and how to use AI on your own server.
-->

Employees are already pasting contracts, customer correspondence and CRM exports into chatbots. For a company, that is processing of personal data — with all the legal requirements that come with it. Let's look at where the risk lies and how to remove it without giving up AI.

> This is an overview for executives, not legal advice. For your specific situation, check the conclusions with a lawyer or the person responsible for personal data processing.

## The problem with cloud AI

When an employee sends text containing a customer's full name, phone number or order details to a cloud AI, the company:

- **transfers personal data to a third party** — the model provider, often without a data processing agreement;
- often **transfers it abroad**, if the provider's servers are located outside the country;
- **loses control** over where and for how long the data is stored and whether it is used for training.

## Russia: Federal Law No. 152-FZ “On Personal Data”

- **Localization (Art. 18, Part 5).** When personal data of Russian citizens is collected, its recording, accumulation and storage must take place in databases located in Russia.
- **Cross-border transfer (Art. 12).** Since March 1, 2023, the operator must notify Roskomnadzor before starting a cross-border transfer, and transfers to a number of countries are restricted.
- **Processing on behalf of the operator (Art. 6, Part 3).** Data may be handed to another party for processing only under an agreement that includes data protection requirements.
- **Liability.** Fines for violations and personal data leaks have increased significantly in recent years.

## Kazakhstan: Law “On Personal Data and Their Protection”

This is Law No. 94-V of 21 May 2013, substantially updated in 2026. Five rules matter to a company adopting AI:

- **Localization (Art. 12, para. 2).** Personal data is stored in a database located in the Republic of Kazakhstan.
- **Cross-border transfer (Art. 16).** Data may go to countries that ensure its protection. For other countries it is allowed only in the cases the law lists, such as the person's consent. With cloud services abroad, resolve this in advance.
- **Consent (Art. 8).** It is given in writing or in another way that lets you prove it was received.
- **Notification (Art. 10-1).** The authorized body is notified when processing starts and stops. Small and medium operators, as classified by the law, are exempt.
- **Automated processing (Art. 19-1).** If a program's decision affects a person's rights, you need their consent or a legal basis, and you must explain the procedure and the right to object.

### Kazakhstan's AI law and Digital Code

- **The Law “On Artificial Intelligence”** (No. 230-VIII of 17 November 2025) has been in force since January 2026. Article 21 requires telling users that a service is provided with the help of AI, so say in the bot's greeting that an AI assistant is answering.
- **The Digital Code** (No. 255-VIII of 9 January 2026) took effect on 12 July 2026. It did not replace the personal data law, which still applies separately.

Texts of the laws (in Russian): [personal data](https://adilet.zan.kz/rus/docs/Z1300000094), [artificial intelligence](https://adilet.zan.kz/rus/docs/Z2500000230), [Digital Code](https://adilet.zan.kz/rus/docs/K2600000255). Articles checked in December 2026.

## How to use AI without breaking the law

The simplest way is to **send the data nowhere**: the AI runs on the company's server, in your country, under your control.

| | Cloud AI | Sekretar24 on your own server |
|---|---|---|
| Where data is processed | at the provider, often abroad | on your server |
| Cross-border transfer | possible | none — with a local model |
| Storage of history and documents | at the provider | in your database |
| Staff access | shared accounts | roles and permissions in the admin panel |
| Auditability | closed source | open source (MIT) |

Sekretar24 is installed on your server in Russia or Kazakhstan and works with a [local model](/local-llm/). There are no cloud providers by default — they are only connected deliberately.

Important: if you reply to customers via WhatsApp or Telegram, the messenger itself is a separate party to the processing, and this must be reflected in your personal data processing policy regardless of where the model runs.

## Frequently asked questions

### Can I upload customer data to ChatGPT?

That is a transfer of personal data to a third party and, as a rule, abroad. Without consents, a data processing agreement and a cross-border transfer notification, the company risks violating 152-FZ. It is safer to anonymize the data or use a model on your own server.

### Does a local LLM solve the 152-FZ issue?

It removes the most acute risk — transferring data to the provider and abroad. The operator's other obligations (consents, policy, database protection) remain and are fulfilled as for any of your information systems.

### Is this suitable for Kazakhstan?

Yes. The secretary is installed on a server in Kazakhstan, and the data is stored in the country, as the personal data law requires. The interface and assistants work in Russian and Kazakh, and there is a ready-made "Lawyer (Kazakhstan)" assistant.
