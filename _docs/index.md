# Home Assistant Octopus Energy

## Features

Below are the main features of the integration

* [Electricity](./entities/electricity.md) and [gas](./entities/gas.md) meter support including consumption data and rate information
* [Custom sensor support for tracking costs of other entities](#cost-tracker-sensors)
* [Custom sensor support for comparing to other tariffs](#tariff-comparison-sensors)
* [Octopus Home mini support](#home-mini)
* [Octopus Home Pro support (Experimental)](#home-pro)
* [Intelligent tariff settings support](#intelligent)
* [Saving sessions support](#octoplus)
* [Wheel of fortune support](#wheel-of-fortune)
* [Account balance support](#account)
* [Heat Pump support](#heat-pumps)

## How to install

There are multiple ways of installing the integration. Once you've installed the integration, you'll need to [setup your account](#how-to-setup) before you can use the integration.

### Marketplace (Home Assistant 2026.11 and above)

[![Open your Home Assistant instance and open this repository in the Marketplace.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=BottlecapDave&repository=homeassistant-octopusenergy&category=integration)

From Home Assistant 2026.11, HACS is built into Home Assistant as the Marketplace, found under `Settings` > `Marketplace`. This integration is available in the Marketplace catalog. To install:

* [Open the integration](https://my.home-assistant.io/redirect/marketplace_repository/?owner=BottlecapDave&repository=homeassistant-octopusenergy&category=integration) in the Marketplace, or search for `Octopus Energy` under `Settings` > `Marketplace`
* If this is your first time using the Marketplace, read the notice and accept it
* Click `Install`, which takes you straight into the [account setup](#how-to-setup)

If you previously installed the integration via HACS, Home Assistant moves it into the Marketplace automatically when you upgrade to 2026.11, so you don't need to reinstall.

### HACS (Home Assistant 2026.10 and below)

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg?style=for-the-badge)](https://github.com/hacs/integration)

If you're on a version of Home Assistant before 2026.11, this integration can be installed directly via HACS. To install:

* [Add the repository](https://my.home-assistant.io/redirect/hacs_repository/?owner=BottlecapDave&repository=homeassistant-octopusenergy&category=integration) to your HACS installation
* Click `Download`
* Restart Home Assistant

### Manual

You should take the latest [published release](https://github.com/BottlecapDave/HomeAssistant-OctopusEnergy/releases). The current state of `develop` will be in flux and therefore possibly subject to change.

To install, place the contents of `custom_components` into the `<config directory>/custom_components` folder of your Home Assistant installation. Once installed, don't forget to restart your home assistant instance for the integration to be picked up.

## How to setup

Please follow the [setup guide](./setup/account.md) to setup your initial account. This guide details the configuration, along with the entities that will be available to you.

## Entities

### Electricity Entities

[Full list of electricity entities](./entities/electricity.md).

### Gas Entities

[Full list of gas entities](./entities/gas.md).

### Home Mini

If you are lucky enough to own an [Octopus Home Mini](https://octopus.energy/blog/octopus-home-mini/) (you can request one via this link), you can now receive this data within Home Assistant. When setting up (or editing) your account within Home Assistant, you will need to check the box next to `I have a Home Mini`. This will gain [electricity entities](./entities/electricity.md#home-minipro-entities) and [gas entities](./entities/gas.md#home-minipro-entities) which can be added to the [energy dashboard](https://www.home-assistant.io/blog/2021/08/04/home-energy-management/).

!!! info

    You will only have the same data exposed in the integration that is available within the Octopus app. There has been reports of gas not appearing within the Octopus app (and integration) straight away, so you might have to wait a few days for this to appear. Once it's available within the Octopus app, if you reload the integration (or restart Home Assistant) then the entities should become available.

!!! warning

    Export sensors are not provided as the data is not available.

### Home Pro

If you are lucky enough to own an [Octopus Home Pro](https://forum.octopus.energy/t/for-the-pro-user/8453/2352/) (note that is is no longer possible to obtain one), you can now receive this data within Home Assistant. When setting up (or editing) your account within Home Assistant, you will need to configure your [Home Pro](./setup/account.md#home-pro-settings). This will gain [electricity entities](./entities/electricity.md#home-minipro-entities) and [gas entities](./entities/gas.md#home-minipro-entities) which can be added to the [energy dashboard](https://www.home-assistant.io/blog/2021/08/04/home-energy-management/).

!!! info

    You will only have the same data exposed in the integration that is available within the Octopus app. There has been reports of gas not appearing within the Octopus app (and integration) straight away, so you might have to wait a few days for this to appear. Once it's available within the Octopus app, if you reload the integration (or restart Home Assistant) then the entities should become available.

!!! warning

    Export sensors are not provided as the data is not available.

### Intelligent

If you are on the [intelligent tariff](https://octopus.energy/smart/intelligent-octopus/), then you'll get a few additional entities when you install the integration. 

[List of intelligent entities](./entities/intelligent.md).

!!! warning
    
    If you switch to the intelligent tariff after you have installed the integration, you will need to reload the integration or restart your Home Assistant instance.

### Account

To support entities relating to the account as a whole, like the account balance. [Full list of account entities](./entities/account.md).

### Octoplus

To support Octopus Energy's [octoplus programme](https://octopus.energy/octoplus/). [Full list of octoplus entites](./entities/octoplus.md).

### Wheel of Fortune

To support the wheel of fortune that is awarded every month to customers. [Full list of wheel of fortune entites](./entities/wheel_of_fortune.md).

### Heat Pumps

To support heat pumps connected to Octopus Energy, like the [Cosy 6](https://octopus.energy/cosy-heat-pump/). [Full list of heat pump entities](./entities/heat_pump.md).

## Cost Tracker Sensors

These sensors track the consumption of other existing sensors and provide a daily cost of those sensors.

Please follow the [setup guide](./setup/cost_tracker.md).

## Tariff Comparison Sensors

These sensors compare the cost of the previous consumption to another tariff to see if you're on the best tariff.

Please follow the [setup guide](./setup/tariff_comparison.md).

## Events

This integration raises several events, which can be used for various tasks like automations. For more information, please see the [events docs](./events.md).

## Services

This integration includes several services. Please review them in the [services doc](./services.md).

## Energy Dashboard

The core sensors have been designed to work with the energy dashboard. Please see the [energy dashboard guide](./setup/energy_dashboard.md) for instructions on how to set this up.

## Blueprints

A selection of [blueprints](./blueprints.md) are available to help get you up and running quickly with the integration.

## Community Contributions

A collection of community contributions can be found on the [community contributions](./community.md) page.

## FAQ

Before raising anything, please read through the [faq](./faq.md). If you have questions, then you can raise a [discussion](https://github.com/BottlecapDave/HomeAssistant-OctopusEnergy/discussions). If you have found a bug or have a feature request please [raise it](https://github.com/BottlecapDave/HomeAssistant-OctopusEnergy/issues) using the appropriate report template.

## Sponsorship

Please see the [sponsorship](./sponsorship.md) page for more information.

## Other Integrations

Please see some of my [other integrations](https://bottlecapdave.github.io/HomeAssistant-Integrations).