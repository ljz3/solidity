contract Base {
    bytes public code = type(Derived).creationCode;
}

contract Derived is Base {}
