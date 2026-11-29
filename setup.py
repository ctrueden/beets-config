#!/usr/bin/env python

from setuptools import find_namespace_packages, setup

setup(
    name='ctrpaths',
    version=2,
    license='Unlicense',
    # Note: beetsplug is a namespace package shared with beets and its
    # plugins, so it must not have an __init__.py.
    packages=find_namespace_packages(include=['ctrpaths', 'beetsplug']),
    install_requires=['beets-romanize[japanese]'],
)
